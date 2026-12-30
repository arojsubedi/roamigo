from datetime import UTC, date, datetime, time
from hashlib import sha256
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .forms import ItemInput, PlanInput
from .models import Creation, Item, Plan


def owned_plan(db: Session, owner_id: int, plan_id: int, *, lock: bool = False) -> Plan:
    query = select(Plan).where(Plan.id == plan_id, Plan.owner_id == owner_id)
    plan = db.scalar(query.with_for_update() if lock else query)
    if plan is None:
        raise HTTPException(404, "Plan unavailable.")
    return plan


def find_item(db: Session, plan: Plan, item_id: int) -> Item | None:
    return db.scalar(select(Item).where(Item.plan_id == plan.id, Item.id == item_id))


def reserve_creation(
    db: Session,
    owner_id: int,
    token: str,
    draft: PlanInput | ItemInput,
    plan: Plan | None = None,
    *,
    idea_id: int | None = None,
) -> tuple[Creation, bool]:
    """Reserve in the write transaction. A concurrent retry waits for the first result."""
    try:
        submission_id = UUID(token)
    except ValueError:
        raise HTTPException(400, "Open a new form and try again.") from None

    operation = f"item:{plan.id}" if plan else "plan"
    if idea_id is not None:
        operation = f"adopt:{idea_id}"
    digest = sha256(draft.model_dump_json().encode()).hexdigest()
    receipt = db.scalar(
        insert(Creation)
        .values(
            owner_id=owner_id,
            operation=operation,
            submission_id=submission_id,
            digest=digest,
            plan_id=plan.id if plan else None,
        )
        .on_conflict_do_nothing()
        .returning(Creation)
    )
    if receipt:
        return receipt, False
    prior = db.get(Creation, (owner_id, operation, submission_id))
    if prior is None or prior.plan_id is None or prior.digest != digest:
        raise HTTPException(409, "This form was already used. Open a new form to make changes.")
    return prior, True


class CalendarError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        self.field = field
        super().__init__(message)


def check_clock(day: date, clock: time, zone: str | None, name: str) -> None:
    if not zone:
        raise CalendarError("zone", "Choose a time zone for the plan to save this time.")
    local = datetime.combine(day, clock, tzinfo=ZoneInfo(zone))
    # A nonexistent wall time changes on a round trip through UTC. Both folds are valid.
    try:
        round_trip = local.astimezone(UTC).astimezone(local.tzinfo)
    except OverflowError:
        raise CalendarError("start_time", "Choose a date within the supported range.") from None
    if round_trip != local:
        raise CalendarError(
            "start_time", f"{name} falls in a daylight-saving gap in {zone}. Choose another time."
        )


def affected_items(db: Session, plan: Plan, draft: PlanInput) -> list[Item]:
    stranded = []
    for item in db.scalars(select(Item).where(Item.plan_id == plan.id, Item.day.is_not(None))):
        if not (
            draft.start_date
            and draft.end_date
            and item.day
            and draft.start_date <= item.day <= draft.end_date
        ):
            stranded.append(item)
        elif item.start_time is not None:
            check_clock(item.day, item.start_time, draft.zone, item.name)
    return stranded


def save_item(plan: Plan, item: Item, draft: ItemInput) -> None:
    if draft.day is not None:
        if not plan.in_range(draft.day):
            raise CalendarError("day", "Choose a date within the plan.")
        if draft.start_time is not None:
            zone = plan.zone or draft.zone
            check_clock(draft.day, draft.start_time, zone, draft.name)
            plan.zone = zone
    elif draft.start_time is not None:
        if item.day is None:
            raise CalendarError("start_time", "Choose a date before adding a time.")
        draft.start_time = None
    for field, value in draft.model_dump(exclude={"zone"}).items():
        setattr(item, field, value)
    plan.touch()


def add_item(db: Session, plan: Plan, draft: ItemInput) -> Item:
    item = Item(plan_id=plan.id)
    save_item(plan, item, draft)
    db.add(item)
    return item
