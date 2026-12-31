from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, select

from roamigo.accounts.auth import Owner, limit, normalize_username
from roamigo.accounts.models import Account
from roamigo.db import DB
from roamigo.plans.models import Plan
from roamigo.plans.service import owned_plan
from roamigo.plans.views import day_query, render_plan
from roamigo.questions.views import shared_questions
from roamigo.sharing.access import exchange, link, reader_plan
from roamigo.sharing.models import Share, ShareChange, SharedAccess
from roamigo.ui import render

router = APIRouter()


class Change(BaseModel):
    submission_id: UUID
    generation: int
    action: Literal["issue", "save", "replace", "revoke", "add", "remove"]
    questions: bool = False
    suggestions: bool = False
    previous: int
    username: str = ""


def permissions(share: Share | None) -> int:
    return int(share.questions) + 2 * int(share.suggestions) if share else 0


@router.get("/plans/{plan_id}/share")
def sharing(request: Request, plan_id: int, owner: Owner, db: DB) -> Response:
    plan = owned_plan(db, owner.id, plan_id)
    return manage(request, db, plan, db.get(Share, plan_id))


def manage(
    request: Request,
    db: DB,
    plan: Plan,
    share: Share | None,
    draft: Change | None = None,
    error: str = "",
) -> Response:
    members = db.execute(
        select(Account.username, SharedAccess.generation)
        .join(SharedAccess, SharedAccess.account_id == Account.id)
        .where(SharedAccess.plan_id == plan.id)
        .order_by(Account.username)
    ).all()
    return render(
        request,
        "sharing/manage.html",
        status_code=422 if error else 200,
        error=error,
        draft=draft,
        members=members,
        day_query=day_query(request, plan),
        plan=plan,
        share=share,
        permissions=permissions(share),
        url=link(request, share) if share and share.active else None,
        submission_id=uuid4(),
    )


@router.post("/plans/{plan_id}/share")
def change(
    request: Request, plan_id: int, owner: Owner, db: DB, change: Annotated[Change, Form()]
) -> Response:
    if change.action == "add":
        limit(request, db, "add-member", 30)
    plan = owned_plan(db, owner.id, plan_id, lock=True)
    action = change.action
    destination = f"/plans/{plan.id}/share{day_query(request, plan)}"
    if action in {"add", "remove"}:
        destination += ("&" if "?" in destination else "?") + (
            "added=1" if action == "add" else "removed=1"
        )
    redirect = RedirectResponse(destination, 303)
    configurable = action in {"issue", "save", "add"}
    receipt_key = str(action)
    if configurable:
        receipt_key += f":{int(change.questions)}{int(change.suggestions)}"
    share = db.get(Share, plan_id)
    if action in {"save", "issue"} and change.username.strip():
        return manage(
            request, db, plan, share, change, "Add this person first or clear the username."
        )
    if action in {"add", "remove"}:
        try:
            username = normalize_username(change.username)
        except ValidationError:
            return manage(
                request, db, plan, share, change, "Enter a username, for example @river_22."
            )
        receipt_key += f":{username}"
    receipt = db.get(ShareChange, (plan_id, change.submission_id))
    if receipt:
        if receipt.action != receipt_key or receipt.generation != change.generation:
            raise HTTPException(409, "This form has already been used. Reopen sharing.")
        return redirect

    if share is None:
        share = Share(
            plan_id=plan_id, generation=0, active=False, suggestions=False, questions=False
        )
        db.add(share)
    if share.generation != change.generation or permissions(share) != change.previous:
        raise HTTPException(409, "Access changed. Reopen sharing to check the current settings.")

    if action in {"add", "remove"}:
        person = db.scalar(select(Account.id).where(Account.username == username))
        if not person or person == owner.id:
            return manage(
                request,
                db,
                plan,
                share,
                change,
                "Check the username. Enter someone else’s exact @username.",
            )
        access = db.get(SharedAccess, (person, plan.id))
        if action == "remove":
            if not access:
                raise HTTPException(409)
            db.delete(access)
        elif not access:
            db.add(SharedAccess(account_id=person, plan_id=plan.id))
        elif access.generation is None:
            return manage(
                request, db, plan, share, change, "This person already has direct access."
            )
        else:
            access.generation = None
    elif action == "issue":
        if share.active:
            raise HTTPException(409)
        share.active = True
    elif action in {"replace", "revoke"}:
        if not share.active:
            raise HTTPException(409)
        share.generation += 1
        share.active = action == "replace"
        db.execute(
            delete(SharedAccess).where(
                SharedAccess.plan_id == plan.id, SharedAccess.generation.is_not(None)
            )
        )
    if not share.generation:
        share.generation = 1
    if configurable:
        share.suggestions = change.suggestions
        share.questions = change.questions
    db.add(
        ShareChange(
            plan_id=plan_id,
            submission_id=change.submission_id,
            generation=change.generation,
            action=receipt_key,
        )
    )
    db.commit()
    return redirect


@router.get("/s/{token}")
def enter(request: Request, db: DB, token: str) -> Response:
    limit(request, db, "share", 60)
    return exchange(request, db, token)


@router.get("/join/{plan_id}")
@router.post("/join/{plan_id}")
def join(
    request: Request,
    plan_id: int,
    owner: Owner,
    db: DB,
    generation: Annotated[int | None, Form()] = None,
) -> Response:
    posting = request.method == "POST"
    plan = db.get(Plan, plan_id, with_for_update=posting)
    share = db.get(Share, plan_id)
    session = request.state.session
    if not plan or not share or not share.active or owner.id == plan.owner_id:
        raise HTTPException(404)
    access = db.get(SharedAccess, (owner.id, plan.id))
    if access and access.allows(share):
        return RedirectResponse(f"/read/{plan.id}", 303)
    if (
        session.data.get("invitation") != plan.id
        or session.data.get("generation") != share.generation
    ):
        raise HTTPException(404)
    if not posting:
        return render(
            request,
            "sharing/join.html",
            title=plan.title,
            generation=share.generation,
            organizer=db.scalar(select(Account.username).where(Account.id == plan.owner_id)),
        )
    if generation != share.generation:
        raise HTTPException(404)
    db.add(SharedAccess(account_id=owner.id, plan_id=plan.id, generation=share.generation))
    session.data.pop("invitation")
    session.data.pop("generation")
    db.commit()
    return RedirectResponse(f"/read/{plan.id}", 303)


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
        answers=shared_questions(db, share),
    )
