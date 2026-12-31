from collections import defaultdict
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlencode

from fastapi import Request, Response
from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from roamigo.accounts.models import Account
from roamigo.ui import recover_draft, render

from .forms import PlanInput
from .models import Item, Plan


def selected_day(plan: Plan, day: str | None) -> date | None:
    if day and day != "all":
        try:
            requested = date.fromisoformat(day)
        except ValueError:
            return None
        if day == requested.isoformat() and plan.in_range(requested):
            return requested
    return None


def day_query(request: Request, plan: Plan) -> str:
    day = selected_day(plan, request.query_params.get("day"))
    return "?" + urlencode({"day": day.isoformat()}) if day else ""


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
        select(
            Item.id, Item.name, Item.place, Item.details, Item.day, Item.start_time, Item.end_time
        )
        .where(Item.plan_id == plan.id)
        .order_by(Item.day.nulls_last(), Item.start_time.nulls_last(), Item.id)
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
        selected=selected,
        agenda=agenda,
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
