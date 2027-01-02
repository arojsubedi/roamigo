from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from roamigo.accounts.auth import Owner, require_profile
from roamigo.db import DB
from roamigo.questions.views import owner_questions
from roamigo.sharing.access import remember_view
from roamigo.sharing.models import Membership
from roamigo.suggestions.routes import owner_ideas
from roamigo.ui import recover_draft, render

from .forms import FormData, ItemInput, NoteInput, PlanInput, field_errors
from .models import DayNote, Item, Plan, PlanArchive
from .service import (
    CalendarError,
    ChangedSubmission,
    add_item,
    affected_items,
    clear_archive,
    find_item,
    owned_plan,
    reserve_creation,
    save_item,
)
from .views import (
    day_notes,
    day_query,
    editor_schedule,
    focused_day,
    gaps_before,
    plan_previews,
    recover_item,
    render_plan,
    selected_day,
)

router = APIRouter(prefix="/plans")
IDEAS = {"weekend": "Weekend away", "dinner": "Dinner with friends", "day-trip": "Day trip"}


@router.get("")
def my_plans(request: Request, db: DB, owner: Owner) -> Response:
    plans = db.scalars(
        select(Plan)
        .where(Plan.owner_id == owner.id)
        .order_by(Plan.updated_at.desc(), Plan.id.desc())
    ).all()
    memberships = (
        select(Plan)
        .join(Membership)
        .where(Membership.account_id == owner.id)
        .order_by(Plan.updated_at.desc(), Plan.id.desc())
    )
    shared = db.scalars(memberships.where(Membership.status == "joined")).all()
    invitations = db.scalars(memberships.where(Membership.status == "invited")).all()
    archived_ids = set(
        db.scalars(select(PlanArchive.plan_id).where(PlanArchive.account_id == owner.id))
    )
    available = [*plans, *shared]
    visible = [plan.id for plan in available if plan.id not in archived_ids]
    joined = db.execute(
        select(Membership.plan_id, func.count())
        .where(Membership.plan_id.in_(visible), Membership.status == "joined")
        .group_by(Membership.plan_id)
    )
    return render(
        request,
        "plans/index.html",
        plans=[plan for plan in plans if plan.id not in archived_ids],
        shared=[plan for plan in shared if plan.id not in archived_ids],
        invitations=invitations,
        archived=[plan for plan in available if plan.id in archived_ids],
        account_id=owner.id,
        previews=plan_previews(db, visible),
        group_sizes={plan_id: count + 1 for plan_id, count in joined},
    )


@router.post("/{plan_id}/archive")
def archive(
    plan_id: int, owner: Owner, db: DB, action: Annotated[Literal["archive", "restore"], Form()]
) -> Response:
    plan = db.get(Plan, plan_id, with_for_update=True)
    if not plan:
        raise HTTPException(404)
    if plan.owner_id != owner.id:
        membership = db.get(Membership, (owner.id, plan.id))
        if not membership or membership.status != "joined":
            raise HTTPException(404)
    if action == "archive":
        db.execute(
            insert(PlanArchive)
            .values(account_id=owner.id, plan_id=plan.id)
            .on_conflict_do_nothing()
        )
    else:
        clear_archive(db, owner.id, plan.id)
    db.commit()
    return RedirectResponse("/plans", 303)


@router.get("/new")
@router.post("/new")
def new_plan(request: Request, db: DB, owner: Owner, values: FormData) -> Response:
    return plan_form(request, db, owner.id, values)


@router.get("/{plan_id}")
def detail(request: Request, db: DB, plan_id: int) -> Response:
    if request.state.session.account_id is None:
        return remember_view(request, db, plan_id)
    owner = require_profile(request, db)
    plan = db.get(Plan, plan_id)
    if plan is None:
        raise HTTPException(404)
    if plan.owner_id != owner.id:
        membership = db.get(Membership, (owner.id, plan_id))
        if not membership or membership.status != "joined":
            raise HTTPException(404)
        return RedirectResponse(f"/read/{plan.id}{day_query(request, plan)}", 303)
    return render_plan(
        request, db, plan, ideas=owner_ideas(db, plan), **owner_questions(db, plan_id)
    )


@router.get("/{plan_id}/edit")
@router.post("/{plan_id}/edit")
def edit_plan(request: Request, db: DB, owner: Owner, plan_id: int, values: FormData) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=request.method == "POST")
    return plan_form(request, db, owner.id, values, plan)


def plan_form(
    request: Request, db: DB, owner_id: int, values: FormData, plan: Plan | None = None
) -> Response:
    prefill = {"title": IDEAS.get(request.query_params.get("idea", ""), "")}

    def editor(
        errors: dict[str, str] | None = None,
        *,
        conflict: bool = False,
        stranded: list[Item] | None = None,
        hidden_notes: list[date] | None = None,
        date_range: str = "",
    ) -> Response:
        return render(
            request,
            "plans/edit_plan.html",
            day_query=day_query(request, plan) if plan else "",
            status_code=409 if conflict else 422 if errors else 200,
            submission_id=values.get("submission_id") or uuid4(),
            plan=plan,
            values=values if request.method == "POST" else plan or prefill,
            errors=errors or {},
            conflict=conflict,
            stranded=stranded,
            hidden_notes=hidden_notes,
            date_range=date_range,
        )

    if request.method == "GET":
        return editor()
    if plan is not None and values.get("revision") != str(plan.revision):
        return editor(conflict=True)
    try:
        draft = PlanInput.model_validate(values)
    except ValidationError as exc:
        return editor(field_errors(exc))
    if date_error := draft.date_error():
        return editor({"end_date": date_error})
    draft.end_date = draft.end_date or draft.start_date

    if plan is None:
        try:
            receipt, replay = reserve_creation(db, owner_id, values.get("submission_id", ""), draft)
        except ChangedSubmission as used:
            saved = owned_plan(db, owner_id, used.plan_id)
            return recover_draft(
                request,
                saved.id,
                {
                    "Title": values["title"],
                    "Start date": values.get("start_date", ""),
                    "End date": values.get("end_date", ""),
                    "Trip overview": values.get("note", ""),
                },
            )
        if replay:
            return RedirectResponse(f"/plans/{receipt.plan_id}", 303)
        plan = Plan(owner_id=owner_id, **draft.model_dump())
        db.add(plan)
        db.flush()
        receipt.plan_id = plan.id
    else:
        stranded = affected_items(db, plan, draft)
        date_range = f"{draft.start_date}/{draft.end_date}"
        hidden_notes = [
            d
            for d in day_notes(db, plan)
            if not (draft.start_date and draft.end_date and draft.start_date <= d <= draft.end_date)
        ]
        if (stranded or hidden_notes) and values.get("unschedule") != date_range:
            return editor(stranded=stranded, hidden_notes=hidden_notes, date_range=date_range)
        for item in stranded:
            item.day = None
            item.start_time = item.end_time = None
        for field, value in draft.model_dump().items():
            setattr(plan, field, value)
        plan.touch()
    destination = f"/plans/{plan.id}{day_query(request, plan)}"
    db.commit()
    return RedirectResponse(destination, 303)


@router.get("/{plan_id}/notes/{day}")
@router.post("/{plan_id}/notes/{day}")
def edit_note(
    request: Request, db: DB, owner: Owner, plan_id: int, day: date, values: FormData
) -> Response:
    posting = request.method == "POST"
    plan = owned_plan(db, owner.id, plan_id, lock=posting)
    if not plan.in_range(day):
        if posting:
            return recover_draft(
                request, plan.id, {"Day": day.isoformat(), "Day note": values.get("note", "")}
            )
        raise HTTPException(404)
    note = db.get(DayNote, (plan.id, day))
    destination = f"/plans/{plan.id}{day_query(request, plan)}#day-{day}"
    conflict = posting and values.get("revision") != str(plan.revision)
    errors = {}
    if posting and not conflict:
        try:
            draft = NoteInput.model_validate(values)
        except ValidationError as exc:
            errors = field_errors(exc)
        else:
            if note and not draft.note:
                db.delete(note)
            elif note:
                note.note = draft.note
            elif draft.note:
                db.add(DayNote(plan_id=plan.id, day=day, note=draft.note))
            plan.touch()
            db.commit()
            return RedirectResponse(destination, 303)
    saved = note.note if note else ""
    return render(
        request,
        "plans/day_note.html",
        409 if conflict else 422 if errors else 200,
        plan=plan,
        day=day,
        destination=destination,
        conflict=conflict,
        errors=errors,
        saved=saved,
        value=values.get("note", "") if posting else saved,
    )


@router.get("/{plan_id}/items/new")
@router.post("/{plan_id}/items/new")
def new_item(request: Request, db: DB, owner: Owner, plan_id: int, values: FormData) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=request.method == "POST")
    return item_form(request, db, plan, values)


@router.get("/{plan_id}/items/{item_id}/edit")
@router.post("/{plan_id}/items/{item_id}/edit")
def edit_item(
    request: Request, db: DB, owner: Owner, plan_id: int, item_id: int, values: FormData
) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=request.method == "POST")
    item = find_item(db, plan, item_id)
    if item is None:
        if request.method == "GET":
            raise HTTPException(404, "Item unavailable.")
        return render(
            request, "plans/unavailable_draft.html", status_code=404, plan=plan, values=values
        )
    return item_form(request, db, plan, values, item)


def item_form(
    request: Request, db: DB, plan: Plan, values: FormData, item: Item | None = None
) -> Response:
    stale = request.method == "POST" and values.get("revision") != str(plan.revision)
    requested = request.query_params.get("day") if item is None else None
    fixed_day = selected_day(plan, requested)
    if fixed_day:
        values = values | {"day": fixed_day.isoformat()}
    elif requested and requested != "all" and request.method == "GET":
        raise HTTPException(404, "This day is no longer in the plan.")

    def editor(errors: dict[str, str] | None = None) -> Response:
        schedule = editor_schedule(db, plan, None, fixed_day)
        gaps = gaps_before(schedule.values())
        requested_gap = (
            request.query_params.get("gap") if fixed_day and request.method == "GET" else None
        )
        gap = next((g for g in gaps.values() if g.key == requested_gap), None)
        defaults = {"day": plan.start_date if plan.start_date == plan.end_date else None}
        return render(
            request,
            "plans/edit_item.html",
            gaps=gaps,
            gap=gap,
            repeat=values.get("after_save") == "another"
            if request.method == "POST"
            else request.query_params.get("added") == "1",
            gap_unavailable=bool(requested_gap and not gap),
            fixed_day=fixed_day,
            selected=focused_day(request, plan),
            schedule=schedule,
            notes=day_notes(db, plan),
            day_query=day_query(request, plan),
            status_code=409 if stale else 422 if errors else 200,
            submission_id=values.get("submission_id") or uuid4(),
            plan=plan,
            item=item,
            conflict=stale,
            errors=errors or {},
            values=values
            if request.method == "POST"
            else item or ({"start_time": gap.start, "end_time": gap.end} if gap else defaults),
        )

    if request.method == "GET":
        return editor()
    try:
        draft = ItemInput.model_validate(values)
    except ValidationError as exc:
        return editor(field_errors(exc))

    query = day_query(request, plan)
    destination = f"/plans/{plan.id}{query}"
    repeat = item is None and values.get("after_save") == "another"
    if item is None:
        if repeat:
            params = {"added": "1"}
            if draft.day:
                params["day"] = draft.day.isoformat()
                if not focused_day(request, plan):
                    params["from"] = "all"
            destination = f"/plans/{plan.id}/items/new{day_query(request, plan, **params)}"
        try:
            _, replay = reserve_creation(
                db, plan.owner_id, values.get("submission_id", ""), draft, plan
            )
        except ChangedSubmission:
            return recover_item(request, plan, values)
        if replay:
            return RedirectResponse(destination, 303)
    if stale:
        return editor()
    try:
        if item is None:
            item = add_item(db, plan, draft)
        else:
            save_item(db, plan, item, draft)
    except CalendarError as exc:
        return editor({exc.field: str(exc)})
    if not repeat:
        db.flush()
        # Moving an activity from a focused day follows it to its new date.
        focus = {"saved": str(item.id)}
        if focused_day(request, plan):
            focus["day"] = item.day.isoformat() if item.day else "all"
        destination = f"/plans/{plan.id}{day_query(request, plan, **focus)}"
    db.commit()
    return RedirectResponse(destination, 303)


@router.get("/{plan_id}/delete")
@router.post("/{plan_id}/delete")
def delete_plan(request: Request, db: DB, owner: Owner, plan_id: int, values: FormData) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=request.method == "POST")
    return confirm_delete(request, db, plan, values)


@router.get("/{plan_id}/items/{item_id}/delete")
@router.post("/{plan_id}/items/{item_id}/delete")
def delete_item(
    request: Request, db: DB, owner: Owner, plan_id: int, item_id: int, values: FormData
) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=request.method == "POST")
    item = find_item(db, plan, item_id)
    if item is None:
        raise HTTPException(404, "Item unavailable.")
    return confirm_delete(request, db, plan, values, item)


def confirm_delete(
    request: Request, db: DB, plan: Plan, values: FormData, item: Item | None = None
) -> Response:
    stale = request.method == "POST" and values.get("revision") != str(plan.revision)
    if request.method == "GET" or stale:
        return render(
            request,
            "plans/delete.html",
            status_code=409 if stale else 200,
            plan=plan,
            item=item,
            day_query=day_query(request, plan),
            conflict=stale,
        )
    if item:
        destination = (
            f"/plans/{plan.id}{day_query(request, plan, removed=str(item.day or 'unscheduled'))}"
        )
        db.delete(item)
        plan.touch()
    else:
        destination = "/plans"
        db.delete(plan)
    db.commit()
    return RedirectResponse(destination, 303)
