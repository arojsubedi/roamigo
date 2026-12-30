from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import Request, Response
from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from roamigo.ui import render

from .forms import PlanInput
from .models import Item, Plan


def selected_day(plan: Plan, day: str | None) -> date | None:
    if day is None and plan.zone:
        today = datetime.now(ZoneInfo(plan.zone)).date()
        return today if plan.in_range(today) else None
    if day and day != "all":
        try:
            requested = date.fromisoformat(day)
        except ValueError:
            return None
        if plan.in_range(requested):
            return requested
    return None


def instant(day: date, clock: time, zone: str) -> str | None:
    local = datetime.combine(day, clock, tzinfo=ZoneInfo(zone))
    # A repeated hour maps to two instants. Keep only the shared wall time in that case.
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        return None
    return local.isoformat()


def render_plan(
    request: Request, db: Session, plan: Plan, *, reader: bool = False, **extra: Any
) -> Response:
    days = []
    if plan.start_date and plan.end_date:
        days = [
            plan.start_date + timedelta(days=offset)
            for offset in range((plan.end_date - plan.start_date).days + 1)
        ]
    selected = selected_day(plan, request.query_params.get("day"))
    agenda: dict[date | None, list[Row[Any]]] = defaultdict(list)
    for item in db.execute(
        select(Item.id, Item.name, Item.place, Item.details, Item.day, Item.start_time)
        .where(Item.plan_id == plan.id)
        .order_by(Item.day.nulls_last(), Item.start_time.nulls_last(), Item.id)
    ):
        agenda[item.day].append(item)

    public_plan = PlanInput.model_validate(plan, from_attributes=True).model_dump()
    public_plan["id"] = plan.id
    if not reader:
        public_plan["revision"] = plan.revision
        if hasattr(request.app.state, "owner_ideas"):
            extra["ideas"] = request.app.state.owner_ideas(db, plan)
    return render(
        request,
        "plans/detail.html",
        plan=public_plan,
        days=days,
        selected=selected,
        agenda=agenda,
        instant=instant,
        reader=reader,
        **extra,
    )
