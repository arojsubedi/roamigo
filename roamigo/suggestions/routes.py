from datetime import date
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from roamigo.accounts.auth import Owner, limit
from roamigo.db import DB
from roamigo.plans.forms import Fields, FormData, ItemInput, field_errors
from roamigo.plans.models import Item, Plan
from roamigo.plans.service import (
    CalendarError,
    ChangedSubmission,
    add_item,
    find_item,
    owned_plan,
    reserve_creation,
    save_item,
)
from roamigo.plans.views import day_notes, day_query, editor_schedule, recover_item
from roamigo.sharing.access import reader_plan
from roamigo.suggestions.models import Idea
from roamigo.ui import recover_draft, render

router = APIRouter()


class Submission(Fields):
    submission_id: UUID
    message: str = Field(min_length=1, max_length=200)
    day: date | None = None
    item_id: int | None = Field(default=None, gt=0, le=2147483647)


def placement(plan: Plan, day: date | None) -> date | None:
    return day if day and plan.in_range(day) else None


def owner_ideas(db: Session, plan: Plan) -> dict[date | None, list[Idea]]:
    query = select(Idea).where(Idea.plan_id == plan.id, Idea.state == "open").order_by(Idea.id)
    groups: dict[date | None, list[Idea]] = {}
    for idea in db.scalars(query):
        groups.setdefault(placement(plan, idea.day), []).append(idea)
    return groups


def compose_form(
    request: Request,
    db: Session,
    plan: Plan,
    day: date | None,
    values: dict[str, str],
    status: int = 200,
    errors: dict[str, str] | None = None,
) -> Response:
    errors = errors or {}
    stale = day is not None and not plan.in_range(day)
    choices = []
    if not stale and (day or not plan.start_date):
        choices = list(
            db.scalars(
                select(Item)
                .where(Item.plan_id == plan.id, Item.day == day)
                .options(defer(Item.details))
                .order_by(Item.start_time.nulls_last(), Item.id)
            )
        )
    selected = values.get("item_id", "all")
    if not stale and selected != "all" and not any(str(i.id) == selected for i in choices):
        errors["item_id"] = "This stop is unavailable. Choose what your idea is about."
    return render(
        request,
        "suggestions/compose.html",
        status_code=status,
        reader=True,
        plan_id=plan.id,
        day_query=day_query(request, plan),
        title=plan.title,
        day=None if stale else day,
        stale=stale,
        choices=choices,
        values=values,
        errors=errors,
    )


@router.get("/read/{plan_id}/suggest")
def compose(request: Request, db: DB, plan_id: int, day: date | None = None) -> Response:
    plan, share = reader_plan(request, db, plan_id)
    if not share.suggestions:
        raise HTTPException(403, "Suggestions are closed.")
    return compose_form(request, db, plan, day, {"submission_id": str(uuid4())})


@router.post("/read/{plan_id}/suggest")
def send(request: Request, db: DB, plan_id: int, form: FormData) -> Response:
    limit(request, db, "suggest", 30)
    plan, share = reader_plan(request, db, plan_id, lock=True)
    if not share.suggestions:
        return render(
            request,
            "suggestions/compose.html",
            status_code=403,
            reader=True,
            plan_id=plan.id,
            day_query=day_query(request, plan),
            title=plan.title,
            closed=True,
            values=form,
        )

    try:
        draft = Submission.model_validate(
            form | {"item_id": None} if form.get("item_id") == "all" else form
        )
    except ValidationError as exc:
        errors = field_errors(exc)
        if "submission_id" in errors or "day" in errors:
            raise HTTPException(422) from None
        if "message" in errors and not form.get("message", "").strip():
            errors["message"] = "Enter an idea."
        day = date.fromisoformat(form["day"]) if form.get("day") else None
        return compose_form(request, db, plan, day, form, 422, errors)

    receipt = db.scalar(
        select(Idea).where(
            Idea.plan_id == plan.id,
            Idea.submission_id == draft.submission_id,
        )
    )
    redirect = RedirectResponse(f"/read/{plan.id}{day_query(request, plan, sent='1')}", 303)
    if receipt:
        if (receipt.message, receipt.author_id, receipt.day, receipt.submitted_item_id) != (
            draft.message,
            request.state.account.id,
            draft.day,
            draft.item_id,
        ):
            subject = "The whole day" if draft.day else "The whole plan"
            if draft.item_id is not None:
                selected = find_item(db, plan, draft.item_id)
                subject = "Stop unavailable"
                if selected and selected.day == draft.day:
                    subject = " · ".join(
                        filter(None, (selected.name, selected.hours, selected.place))
                    )
            return recover_draft(
                request,
                plan.id,
                {
                    "About": subject,
                    "Idea": draft.message,
                    "Date": draft.day.isoformat() if draft.day else "",
                },
                reader=True,
            )
        return redirect
    if draft.day and not plan.in_range(draft.day):
        return compose_form(request, db, plan, draft.day, form, 409)
    if draft.item_id is not None:
        target = find_item(db, plan, draft.item_id)
        if not target or target.day != draft.day or (draft.day is None and plan.start_date):
            return compose_form(request, db, plan, draft.day, form, 409)
    db.add(
        Idea(
            plan_id=plan.id,
            author_id=request.state.account.id,
            submitted_item_id=draft.item_id,
            **draft.model_dump(),
        )
    )
    db.commit()
    return redirect


def find_idea(
    db: Session, plan: Plan, idea_id: int, *, lock: bool = False, require_open: bool = True
) -> Idea:
    query = select(Idea).where(Idea.plan_id == plan.id, Idea.id == idea_id)
    idea = db.scalar(query.with_for_update() if lock else query)
    if not idea:
        raise HTTPException(404)
    if require_open and idea.state != "open":
        raise HTTPException(409, "This idea has already been reviewed.")
    return idea


def review_form(
    request: Request,
    db: Session,
    plan: Plan,
    idea: Idea,
    item: Item | None,
    values: dict[str, str] | None = None,
    errors: dict[str, str] | None = None,
    *,
    conflict: bool = False,
) -> Response:
    choices = []
    if item is None:
        # Put the suggested day first, keeping the rest in itinerary order.
        query = select(Item).where(Item.plan_id == plan.id).options(defer(Item.details))
        if idea.day:
            query = query.order_by((Item.day == idea.day).desc().nulls_last())
        query = query.order_by(Item.day.nulls_last(), Item.start_time.nulls_last(), Item.id)
        choices = list(db.scalars(query))
    return render(
        request,
        "suggestions/review.html",
        status_code=409 if conflict else 422 if errors else 200,
        plan=plan,
        idea=idea,
        day_query=day_query(request, plan),
        notes=day_notes(db, plan),
        schedule=editor_schedule(db, plan, item),
        item=item,
        choices=choices,
        submission_id=values.get("submission_id") if values else uuid4(),
        values=values or item or {"day": placement(plan, idea.day)},
        errors=errors or {},
        conflict=conflict,
    )


@router.get("/plans/{plan_id}/ideas/{idea_id}")
def review(
    request: Request, db: DB, owner: Owner, plan_id: int, idea_id: int, item_id: int | None = None
) -> Response:
    plan = owned_plan(db, owner.id, plan_id)
    idea = find_idea(db, plan, idea_id)
    item = find_item(db, plan, item_id) if item_id is not None else None
    if item_id is not None and item is None and item_id != idea.submitted_item_id:
        raise HTTPException(404, "Item unavailable.")
    return review_form(request, db, plan, idea, item)


@router.post("/plans/{plan_id}/ideas/{idea_id}/dismiss")
def dismiss(request: Request, db: DB, owner: Owner, plan_id: int, idea_id: int) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=True)
    idea = find_idea(db, plan, idea_id, lock=True)
    idea.state = "dismissed"
    redirect = RedirectResponse(f"/plans/{plan.id}{day_query(request, plan) or '?day=all'}", 303)
    db.commit()
    return redirect


@router.post("/plans/{plan_id}/ideas/{idea_id}")
def adopt(
    request: Request,
    db: DB,
    owner: Owner,
    plan_id: int,
    idea_id: int,
    form: FormData,
    item_id: int | None = None,
) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=True)
    redirect = RedirectResponse(f"/plans/{plan.id}{day_query(request, plan) or '?day=all'}", 303)
    errors: dict[str, str] = {}
    try:
        draft = ItemInput.model_validate(form)
    except ValidationError as exc:
        errors = field_errors(exc)
    else:
        try:
            receipt, replay = reserve_creation(
                db,
                owner.id,
                form.get("submission_id", ""),
                draft,
                plan,
                idea_id=idea_id,
                item_id=item_id,
            )
        except ChangedSubmission as used:
            if used.plan_id != plan.id:
                raise HTTPException(404) from None
            return recover_item(request, plan, form)
        if replay:
            if receipt.plan_id != plan_id:
                raise HTTPException(404)
            return redirect

    idea = find_idea(db, plan, idea_id, lock=True, require_open=False)
    if idea.state != "open":
        return render(
            request,
            "plans/unavailable_draft.html",
            status_code=409,
            plan=plan,
            values=form,
            reviewed=True,
        )
    item = find_item(db, plan, item_id) if item_id is not None else None
    if item_id is not None and item is None:
        return render(
            request, "plans/unavailable_draft.html", status_code=404, plan=plan, values=form
        )
    conflict = form.get("revision") != str(plan.revision)
    if (
        not errors
        and not conflict
        and item
        and draft == ItemInput.model_validate(item, from_attributes=True)
    ):
        errors["form"] = "Make a change before saving, or cancel to keep the suggestion open."
    if conflict or errors:
        return review_form(request, db, plan, idea, item, form, errors, conflict=conflict)
    try:
        if item is None:
            add_item(db, plan, draft)
        else:
            save_item(db, plan, item, draft)
    except CalendarError as exc:
        return review_form(request, db, plan, idea, item, form, {exc.field: str(exc)})

    idea.state = "adopted"
    db.commit()
    return redirect
