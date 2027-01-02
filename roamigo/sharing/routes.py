from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from roamigo.accounts.auth import Owner, limit, normalize_username
from roamigo.accounts.models import Account
from roamigo.db import DB
from roamigo.plans.models import Plan
from roamigo.plans.service import clear_archive, owned_plan
from roamigo.plans.views import day_query, render_plan
from roamigo.questions.views import shared_questions
from roamigo.sharing.access import exchange, link, reader_plan, remember_view
from roamigo.sharing.models import Membership, Share, ShareChange
from roamigo.ui import render

router = APIRouter()


class Change(BaseModel):
    submission_id: UUID
    generation: int
    action: Literal["issue", "save", "revoke", "invite"]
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
        select(Account.full_name, Account.username, Membership.status, Membership.token)
        .join(Membership, Membership.account_id == Account.id)
        .where(Membership.plan_id == plan.id, Membership.status != "removed")
        .order_by(Membership.status.desc(), Account.full_name, Account.id)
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
        url=link(request, share) + day_query(request, plan) if share and share.active else None,
        submission_id=uuid4(),
    )


@router.post("/plans/{plan_id}/share")
def change(
    request: Request, plan_id: int, owner: Owner, db: DB, change: Annotated[Change, Form()]
) -> Response:
    if change.action == "invite":
        limit(request, db, "invite", 30)
    plan = owned_plan(db, owner.id, plan_id, lock=True)
    share = db.get(Share, plan.id)
    action = change.action
    query = day_query(request, plan)
    if action == "invite":
        query += ("&" if query else "?") + "invited=1"
    destination = RedirectResponse(f"/plans/{plan.id}/share{query}", 303)
    key = f"{action}:{int(change.questions)}{int(change.suggestions)}"
    if action == "invite":
        try:
            username = normalize_username(change.username)
        except ValidationError:
            return manage(
                request, db, plan, share, change, "Enter a username, for example @river_22."
            )
        key += f":{username}"
    elif change.username.strip():
        return manage(
            request, db, plan, share, change, "Send this invitation first or clear the username."
        )
    receipt = db.get(ShareChange, (plan.id, change.submission_id))
    if receipt:
        if receipt.action != key or receipt.generation != change.generation:
            raise HTTPException(409, "This form was already used. Reopen sharing.")
        return destination
    generation = share.generation if share else 0
    if generation != change.generation or permissions(share) != change.previous:
        raise HTTPException(409, "Sharing changed. Reopen sharing to check the current settings.")

    if action == "invite":
        target = db.scalar(select(Account.id).where(Account.username == username).with_for_update())
        if not target:
            return manage(
                request,
                db,
                plan,
                share,
                change,
                "We couldn’t find that username. Check the spelling or send an invitation link.",
            )
        if target == owner.id:
            return manage(
                request,
                db,
                plan,
                share,
                change,
                "You’re the organizer. Enter someone else’s username.",
            )
        membership = db.get(Membership, (target, plan.id))
        if membership and membership.status != "removed":
            message = (
                "They’ve already joined. You’ll find them under People."
                if membership.status == "joined"
                else "They already have an invitation. They can accept it in My plans."
            )
            return manage(request, db, plan, share, change, message)
        if membership:
            membership.status = "invited"
            membership.token = uuid4()
        else:
            db.add(Membership(plan_id=plan.id, account_id=target, status="invited"))

    if not share:
        share = Share(plan_id=plan.id, generation=1, active=False)
        db.add(share)
    if action == "revoke":
        if not share.active:
            raise HTTPException(409)
        share.generation += 1
        share.active = False
    else:
        if action == "issue":
            if share.active:
                raise HTTPException(409)
            share.active = True
        share.questions = change.questions
        share.suggestions = change.suggestions
    db.add(
        ShareChange(
            plan_id=plan.id,
            submission_id=change.submission_id,
            generation=change.generation,
            action=key,
        )
    )
    db.commit()
    return destination


@router.post("/plans/{plan_id}/people/{token}/remove")
def remove(request: Request, plan_id: int, token: UUID, owner: Owner, db: DB) -> Response:
    plan = owned_plan(db, owner.id, plan_id, lock=True)
    member = db.scalar(
        select(Membership).where(Membership.plan_id == plan.id, Membership.token == token)
    )
    if not member:
        raise HTTPException(404)
    clear_archive(db, member.account_id, plan.id)
    member.status = "removed"
    db.commit()
    return RedirectResponse(f"/plans/{plan.id}/share{day_query(request, plan)}", 303)


@router.get("/plans/{plan_id}/people")
def organizer_people(request: Request, plan_id: int, db: DB, owner: Owner) -> Response:
    return roster(request, db, owned_plan(db, owner.id, plan_id), organizer=True)


@router.get("/read/{plan_id}/people")
def people(request: Request, plan_id: int, db: DB) -> Response:
    plan, _ = reader_plan(request, db, plan_id)
    return roster(request, db, plan, organizer=False)


def roster(request: Request, db: DB, plan: Plan, *, organizer: bool) -> Response:
    members = db.execute(
        select(Account.full_name, Membership.account_id, Membership.token)
        .join(Membership, Account.id == Membership.account_id)
        .where(Membership.plan_id == plan.id, Membership.status == "joined")
        .order_by(Account.full_name, Account.id)
    ).all()
    return render(
        request,
        "sharing/people.html",
        is_organizer=organizer,
        plan_id=plan.id,
        title=plan.title,
        organizer=db.scalar(select(Account.full_name).where(Account.id == plan.owner_id)),
        members=members,
        day_query=day_query(request, plan),
    )


@router.post("/read/{plan_id}/leave")
def leave(request: Request, plan_id: int, db: DB, token: Annotated[UUID, Form()]) -> Response:
    plan, _ = reader_plan(request, db, plan_id, lock=True)
    member = db.get_one(Membership, (request.state.account.id, plan.id))
    if member.token != token:
        raise HTTPException(409)
    clear_archive(db, member.account_id, plan.id)
    db.delete(member)
    db.commit()
    return RedirectResponse("/plans", 303)


@router.get("/s/{token}")
def enter(request: Request, db: DB, token: str) -> Response:
    limit(request, db, "share", 60)
    return exchange(request, db, token)


@router.get("/join/{plan_id}")
@router.post("/join/{plan_id}")
def join(
    request: Request,
    plan_id: int,
    participant: Owner,
    db: DB,
    invitation: Annotated[str, Form()] = "",
    decision: Annotated[Literal["join", "decline"], Form()] = "join",
) -> Response:
    posting = request.method == "POST"
    plan = db.get(Plan, plan_id, with_for_update=posting)
    share = db.get(Share, plan_id)
    if not plan or not share or participant.id == plan.owner_id:
        raise HTTPException(404)
    membership = db.get(Membership, (participant.id, plan.id))
    if membership and membership.status == "joined":
        return RedirectResponse(f"/read/{plan.id}{day_query(request, plan)}", 303)
    session = request.state.session
    if membership:
        if membership.status != "invited":
            raise HTTPException(404)
        expected = str(membership.token)
    elif (
        share.active
        and session.data.get("invitation") == plan.id
        and session.data.get("generation") == share.generation
    ):
        expected = str(share.generation)
    else:
        raise HTTPException(404)
    if not posting:
        return render(
            request,
            "sharing/join.html",
            title=plan.title,
            invitation=expected,
            personal=membership is not None,
            organizer=db.scalar(select(Account.full_name).where(Account.id == plan.owner_id)),
        )
    if invitation != expected:
        raise HTTPException(404)
    if session.data.get("invitation") == plan.id:
        session.data.pop("invitation", None)
        session.data.pop("generation", None)
    if decision == "decline":
        if membership:
            db.delete(membership)
        db.commit()
        return RedirectResponse("/plans", 303)
    if membership:
        membership.status = "joined"
        membership.token = uuid4()
    else:
        db.add(Membership(account_id=participant.id, plan_id=plan.id, status="joined"))
    db.commit()
    return RedirectResponse(f"/read/{plan.id}{day_query(request, plan)}", 303)


@router.get("/read/{plan_id}")
def read(request: Request, plan_id: int, db: DB) -> Response:
    if request.state.session.account_id is None:
        return remember_view(request, db, plan_id)
    plan = db.get(Plan, plan_id)
    if plan and plan.owner_id == request.state.session.account_id:
        return RedirectResponse(f"/plans/{plan.id}{day_query(request, plan)}", 303)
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
