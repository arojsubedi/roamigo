from datetime import date
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from roamigo.accounts.auth import Owner, limit
from roamigo.db import DB
from roamigo.plans.forms import ZONES, Fields, FormData, ItemInput, field_errors
from roamigo.plans.models import Plan
from roamigo.plans.service import CalendarError, add_item, owned_plan, reserve_creation
from roamigo.sharing.access import reader_plan
from roamigo.suggestions.models import Idea
from roamigo.ui import render

router = APIRouter()


class Submission(Fields):
    submission_id: UUID
    message: str = Field(min_length=1, max_length=200)
    sender: str = Field(default="", max_length=80)
    day: date | None = None


def placement(plan: Plan, day: date | None) -> date | None:
    return day if day and plan.in_range(day) else None


def owner_ideas(db: Session, plan: Plan) -> dict[date | None, list[Idea]]:
    query = select(Idea).where(Idea.plan_id == plan.id, Idea.state == "open").order_by(Idea.id)
    groups: dict[date | None, list[Idea]] = {}
    for idea in db.scalars(query):
        groups.setdefault(placement(plan, idea.day), []).append(idea)
    return groups


@router.get("/read/{plan_id}/suggest")
def compose(request: Request, db: DB, plan_id: int, day: date | None = None) -> Response:
    plan, share = reader_plan(request, db, plan_id)
    if not share.suggestions:
        raise HTTPException(403, "Suggestions are closed.")
    return render(
        request,
        "suggestions/compose.html",
        reader=True,
        plan_id=plan.id,
        title=plan.title,
        generation=share.generation,
        day=placement(plan, day),
        values={"submission_id": uuid4()},
        errors={},
    )


@router.post("/read/{plan_id}/suggest")
def send(request: Request, db: DB, plan_id: int, form: FormData) -> Response:
    limit(request, db, "suggest", 30)
    plan, share = reader_plan(request, db, plan_id, lock=True)
    if form.get("generation") != str(share.generation):
        raise HTTPException(404)
    if not share.suggestions:
        return render(
            request,
            "suggestions/compose.html",
            status_code=403,
            reader=True,
            plan_id=plan.id,
            title=plan.title,
            closed=True,
            values=form,
        )

    try:
        draft = Submission.model_validate(form)
    except ValidationError as exc:
        errors = field_errors(exc)
        if "submission_id" in errors or "day" in errors:
            raise HTTPException(422) from None
        if "message" in errors and not form.get("message", "").strip():
            errors["message"] = "Enter an idea."
        return render(
            request,
            "suggestions/compose.html",
            status_code=422,
            reader=True,
            plan_id=plan.id,
            title=plan.title,
            generation=share.generation,
            day=form.get("day"),
            values=form,
            errors=errors,
        )

    receipt = db.scalar(
        select(Idea).where(
            Idea.plan_id == plan.id,
            Idea.generation == share.generation,
            Idea.submission_id == draft.submission_id,
        )
    )
    redirect = RedirectResponse(f"/read/{plan.id}?sent=1", 303)
    if receipt:
        if (receipt.message, receipt.sender, receipt.day) != (
            draft.message,
            draft.sender,
            draft.day,
        ):
            raise HTTPException(409, "This idea has already been sent.")
        return redirect
    if draft.day and not plan.in_range(draft.day):
        return render(
            request,
            "suggestions/compose.html",
            status_code=409,
            reader=True,
            plan_id=plan.id,
            title=plan.title,
            generation=share.generation,
            day=None,
            stale=True,
            values=form,
            errors={},
        )
    db.add(Idea(plan_id=plan.id, generation=share.generation, **draft.model_dump()))
    db.commit()
    return redirect


def find_idea(db: Session, plan: Plan, idea_id: int, *, lock: bool = False) -> Idea:
    query = select(Idea).where(Idea.plan_id == plan.id, Idea.id == idea_id)
    idea = db.scalar(query.with_for_update() if lock else query)
    if not idea:
        raise HTTPException(404)
    if idea.state != "open":
        raise HTTPException(409, "This idea has already been reviewed.")
    return idea


@router.get("/plans/{plan_id}/ideas/{idea_id}")
def review(request: Request, db: DB, owner: Owner, plan_id: int, idea_id: int) -> Response:
    plan = owned_plan(db, owner.id, plan_id)
    idea = find_idea(db, plan, idea_id)
    return render(
        request,
        "suggestions/review.html",
        plan=plan,
        idea=idea,
        zones=ZONES,
        values={
            "submission_id": uuid4(),
            "name": idea.message,
            "day": placement(plan, idea.day),
        },
        errors={},
    )


@router.post("/plans/{plan_id}/ideas/{idea_id}/dismiss")
def dismiss(db: DB, owner: Owner, plan_id: int, idea_id: int) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=True)
    idea = find_idea(db, plan, idea_id, lock=True)
    idea.state = "dismissed"
    db.commit()
    return RedirectResponse(f"/plans/{plan_id}?day=all", 303)


@router.post("/plans/{plan_id}/ideas/{idea_id}")
def adopt(
    request: Request, db: DB, owner: Owner, plan_id: int, idea_id: int, form: FormData
) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=True)
    redirect = RedirectResponse(f"/plans/{plan_id}?day=all", 303)
    errors: dict[str, str] = {}
    try:
        draft = ItemInput.model_validate(form)
    except ValidationError as exc:
        errors = field_errors(exc)
    else:
        receipt, replay = reserve_creation(
            db, owner.id, form.get("submission_id", ""), draft, plan, idea_id=idea_id
        )
        if replay:
            if receipt.plan_id != plan_id:
                raise HTTPException(404)
            return redirect

    idea = find_idea(db, plan, idea_id, lock=True)
    conflict = form.get("revision") != str(plan.revision)
    if not conflict and not errors:
        try:
            add_item(db, plan, draft)
        except CalendarError as exc:
            errors[exc.field] = str(exc)
        else:
            idea.state = "adopted"
            db.commit()
            return redirect

    return render(
        request,
        "suggestions/review.html",
        status_code=409 if conflict else 422,
        plan=plan,
        idea=idea,
        zones=ZONES,
        values=form,
        errors=errors,
        conflict=conflict,
    )
