from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from itertools import pairwise
from typing import Any, NamedTuple
from urllib.parse import urlencode

from fastapi import Request, Response
from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session, load_only

from roamigo.accounts.models import Account
from roamigo.ui import recover_draft, render

from .forms import PlanInput
from .models import DayNote, Item, Plan, interval

AGENDA_ORDER = (Item.day.nulls_last(), Item.start_time.nulls_last(), Item.id)


def selected_day(plan: Plan, day: str | None) -> date | None:
    if day and day != "all":
        try:
            requested = date.fromisoformat(day)
        except ValueError:
            return None
        if day == requested.isoformat() and plan.in_range(requested):
            return requested
    return None


def focused_day(request: Request, plan: Plan) -> date | None:
    if request.query_params.get("from") == "all" or plan.start_date == plan.end_date:
        return None
    return selected_day(plan, request.query_params.get("day"))


def day_query(request: Request, plan: Plan, **extra: str) -> str:
    """Only carry a valid itinerary selection across routes, never an arbitrary return URL."""
    params = request.query_params
    day = focused_day(request, plan)
    query = {}
    if day:
        query["day"] = day.isoformat()
    if params.get("view") == "timeline":
        query["view"] = "timeline"
    query.update(extra)
    return "?" + urlencode(query) if query else ""


def day_notes(db: Session, plan: Plan) -> dict[date, str]:
    if not plan.start_date or not plan.end_date:
        return {}
    notes = db.scalars(
        select(DayNote)
        .where(DayNote.plan_id == plan.id, DayNote.day.between(plan.start_date, plan.end_date))
        .order_by(DayNote.day)
    )
    return {entry.day: entry.note for entry in notes}


def plan_previews(db: Session, ids: list[int]) -> dict[int, list[Row[Any]]]:
    """Fetch just the opening stops and total for each accessible plan."""
    groups: dict[int, list[Row[Any]]] = defaultdict(list)
    if not ids:
        return groups
    ranked = (
        select(
            Item.plan_id,
            Item.name,
            Item.place,
            Item.day,
            Item.start_time,
            func.count().over(partition_by=Item.plan_id).label("total"),
            func.row_number()
            .over(partition_by=Item.plan_id, order_by=AGENDA_ORDER)
            .label("position"),
        )
        .where(Item.plan_id.in_(ids))
        .subquery()
    )
    for row in db.execute(
        select(ranked).where(ranked.c.position <= 2).order_by(ranked.c.plan_id, ranked.c.position)
    ):
        groups[row.plan_id].append(row)
    return groups


class Gap(NamedTuple):
    start: str
    end: str
    duration: str

    @property
    def key(self) -> str:
        return f"{self.start}-{self.end}"


def gaps_before(days: Iterable[Sequence[Item | Row[Any]]]) -> dict[int, Gap]:
    """Index positive gaps by the next stop, within each ordered day."""
    gaps = {}
    for stops in days:
        for previous, current in pairwise(stops):
            start, end = previous.end_time, current.start_time
            if start and end and start < end:
                gaps[current.id] = Gap(f"{start:%H:%M}", f"{end:%H:%M}", interval(start, end))
    return gaps


def editor_schedule(
    db: Session, plan: Plan, item: Item | None, day: date | None = None
) -> dict[date | None, list[Item]]:
    """Only the fields needed to compare stops. A fixed-day form needs one day."""
    query = (
        select(Item)
        .options(load_only(Item.name, Item.day, Item.start_time, Item.end_time))
        .where(Item.plan_id == plan.id)
    )
    if day:
        query = query.where(Item.day == day)
    if item:
        query = query.where(Item.id != item.id)
    groups: dict[date | None, list[Item]] = defaultdict(list)
    for stop in db.scalars(query.order_by(*AGENDA_ORDER)):
        groups[stop.day].append(stop)
    return groups


def render_plan(
    request: Request, db: Session, plan: Plan, *, reader: bool = False, **extra: Any
) -> Response:
    days = []
    if plan.start_date and plan.end_date:
        days = [
            plan.start_date + timedelta(days=offset)
            for offset in range((plan.end_date - plan.start_date).days + 1)
        ]
    selected = focused_day(request, plan)
    agenda: dict[date | None, list[Row[Any]]] = defaultdict(list)
    for item in db.execute(
        select(
            Item.id, Item.name, Item.place, Item.details, Item.day, Item.start_time, Item.end_time
        )
        .where(Item.plan_id == plan.id)
        .order_by(*AGENDA_ORDER)
    ):
        agenda[item.day].append(item)

    public_plan = PlanInput.model_validate(plan, from_attributes=True).model_dump()
    public_plan["id"] = plan.id
    if not reader:
        public_plan["revision"] = plan.revision
    return render(
        request,
        "plans/detail.html",
        plan=public_plan,
        days=days,
        notes=day_notes(db, plan),
        day_query=day_query(request, plan),
        timeline=request.query_params.get("view") == "timeline",
        selected=selected,
        agenda=agenda,
        gaps=gaps_before(agenda.values()),
        interval=interval,
        has_times=any(item.start_time for rows in agenda.values() for item in rows),
        items_by_id={item.id: item for rows in agenda.values() for item in rows}
        if not reader
        else {},
        organizer=db.scalar(select(Account.full_name).where(Account.id == plan.owner_id))
        if extra.get("answers")
        else None,
        reader=reader,
        **extra,
    )


def recover_item(request: Request, plan: Plan, values: dict[str, str]) -> Response:
    return recover_draft(
        request,
        plan.id,
        {
            "Name": values["name"],
            "Date": values.get("day", ""),
            "Start time": values.get("start_time", ""),
            "End time": values.get("end_time", ""),
            "Place or meeting point": values.get("place", ""),
            "Details": values.get("details", ""),
        },
    )
