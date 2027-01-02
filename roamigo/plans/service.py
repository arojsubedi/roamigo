from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .forms import ItemInput, PlanInput
from .models import Creation, Item, Plan, PlanArchive


def clear_archive(db: Session, account_id: int, plan_id: int) -> None:
    db.execute(
        delete(PlanArchive).where(
            PlanArchive.account_id == account_id, PlanArchive.plan_id == plan_id
        )
    )


def owned_plan(db: Session, owner_id: int, plan_id: int, *, lock: bool = False) -> Plan:
    query = select(Plan).where(Plan.id == plan_id, Plan.owner_id == owner_id)
    plan = db.scalar(query.with_for_update() if lock else query)
    if plan is None:
        raise HTTPException(404, "Plan unavailable.")
    return plan


def find_item(db: Session, plan: Plan, item_id: int) -> Item | None:
    return db.scalar(select(Item).where(Item.plan_id == plan.id, Item.id == item_id))


class ChangedSubmission(Exception):
    def __init__(self, plan_id: int):
        self.plan_id = plan_id


def reserve_creation(
    db: Session,
    owner_id: int,
    token: str,
    draft: PlanInput | ItemInput,
    plan: Plan | None = None,
    *,
    idea_id: int | None = None,
    item_id: int | None = None,
) -> tuple[Creation, bool]:
    """Reserve in the write transaction. A concurrent retry waits for the first result."""
    try:
        submission_id = UUID(token)
    except ValueError:
        raise HTTPException(400, "Open a new form and try again.") from None

    operation = f"item:{plan.id}" if plan else "plan"
    if idea_id is not None:
        operation = f"adopt:{idea_id}"
    payload = draft.model_dump_json()
    if item_id is not None:
        payload = f"update:{item_id}:{payload}"
    digest = sha256(payload.encode()).hexdigest()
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
    if prior is None or prior.plan_id is None:
        raise HTTPException(409, "This form was already used. Open a new form to make changes.")
    if prior.digest != digest:
        raise ChangedSubmission(prior.plan_id)
    return prior, True


class CalendarError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        self.field = field
        super().__init__(message)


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
    return stranded


def check_times(db: Session, plan: Plan, item: Item, draft: ItemInput) -> None:
    start, end = draft.start_time, draft.end_time
    if draft.day is None:
        return
    if start is None:
        raise CalendarError("start_time", "Add a start time first.")
    if end is None:
        raise CalendarError("end_time", "Add an end time.")
    if end <= start:
        raise CalendarError("end_time", "Choose a later end time.")

    # The caller holds the plan lock through commit, including on suggestion adoption.
    # Equal starts collide. Otherwise the earlier stop must extend past the later start.
    overlap = (Item.start_time == start) | ((Item.start_time < start) & (Item.end_time > start))
    overlap |= (Item.start_time > start) & (Item.start_time < end)
    query = select(Item).where(Item.plan_id == plan.id, Item.day == draft.day, overlap)
    if item.id is not None:
        query = query.where(Item.id != item.id)
    other = db.scalar(query.order_by(Item.start_time, Item.id).limit(1))
    if other:
        field = "end_time" if other.start_time and start < other.start_time else "start_time"
        raise CalendarError(field, f"Overlaps “{other.name}” ({other.hours}).")


def save_item(db: Session, plan: Plan, item: Item, draft: ItemInput) -> None:
    if draft.day is not None:
        if not plan.in_range(draft.day):
            raise CalendarError("day", "Choose a date within the plan.")
    elif draft.start_time is not None or draft.end_time is not None:
        if item.day is None:
            raise CalendarError("start_time", "Choose a date before adding a time.")
        draft.start_time = draft.end_time = None
    check_times(db, plan, item, draft)
    for field, value in draft.model_dump().items():
        setattr(item, field, value)
    plan.touch()


def add_item(db: Session, plan: Plan, draft: ItemInput) -> Item:
    item = Item(plan_id=plan.id)
    save_item(db, plan, item, draft)
    db.add(item)
    return item
