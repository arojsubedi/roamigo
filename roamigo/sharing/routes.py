from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from roamigo.accounts.auth import Owner, limit
from roamigo.db import DB
from roamigo.plans.service import owned_plan
from roamigo.plans.views import day_query, render_plan
from roamigo.questions.views import public_answers
from roamigo.sharing.access import exchange, link, reader_plan
from roamigo.sharing.models import Share, ShareChange
from roamigo.ui import render

router = APIRouter()


class Change(BaseModel):
    submission_id: UUID
    generation: int
    action: Literal[
        "issue", "replace", "revoke", "enable", "disable", "open_questions", "close_questions"
    ]


@router.get("/plans/{plan_id}/share")
def sharing(request: Request, plan_id: int, owner: Owner, db: DB) -> Response:
    plan = owned_plan(db, owner.id, plan_id)
    share = db.get(Share, plan_id)
    return render(
        request,
        "sharing/manage.html",
        day_query=day_query(request, plan),
        plan=plan,
        share=share,
        url=link(request, share) if share and share.active else None,
        submission_id=uuid4(),
    )


@router.post("/plans/{plan_id}/share")
def change(
    request: Request, plan_id: int, owner: Owner, db: DB, change: Annotated[Change, Form()]
) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=True)
    redirect = RedirectResponse(f"/plans/{plan_id}/share{day_query(request, plan)}", 303)
    receipt = db.get(ShareChange, (plan_id, change.submission_id))
    if receipt:
        if receipt.action != change.action or receipt.generation != change.generation:
            raise HTTPException(409, "This form has already been used. Refresh sharing.")
        return redirect

    share = db.get(Share, plan_id)
    if share is None:
        share = Share(plan_id=plan_id, generation=0, active=False, suggestions=False)
        db.add(share)
    expected_active = change.action != "issue"
    if share.generation != change.generation or share.active != expected_active:
        raise HTTPException(409, "This link has changed. Refresh sharing.")

    if change.action in {"enable", "disable"}:
        share.suggestions = change.action == "enable"
    elif change.action in {"open_questions", "close_questions"}:
        share.questions = change.action == "open_questions"
    else:
        share.generation += 1
        share.active = change.action != "revoke"
        share.suggestions = False
        share.questions = False
    db.add(ShareChange(plan_id=plan_id, **change.model_dump()))
    db.commit()
    return redirect


@router.get("/s/{token}")
def enter(request: Request, db: DB, token: str) -> Response:
    limit(request, db, "share", 60)
    plan_id = exchange(request, db, token)
    db.commit()
    return RedirectResponse(f"/read/{plan_id}", 303)


@router.get("/read/{plan_id}")
def read(request: Request, plan_id: int, db: DB) -> Response:
    plan, share = reader_plan(request, db, plan_id)
    return render_plan(
        request,
        db,
        plan,
        reader=True,
        suggestions_enabled=share.suggestions,
        questions_enabled=share.questions,
        answers=public_answers(db, share),
    )
