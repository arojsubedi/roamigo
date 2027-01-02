from datetime import date
from hashlib import sha256
from urllib.parse import urlencode

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse
from itsdangerous import BadData, URLSafeSerializer
from sqlalchemy.orm import Session

from roamigo.accounts.auth import require_profile
from roamigo.accounts.models import Account
from roamigo.plans.models import Plan
from roamigo.plans.views import day_query
from roamigo.sharing.models import Membership, Share


def _serializer(request: Request) -> URLSafeSerializer:
    return URLSafeSerializer(
        request.app.state.settings.secret_key,
        salt="roamigo.share",
        signer_kwargs={"digest_method": sha256},
    )


def link(request: Request, share: Share) -> str:
    token = _serializer(request).dumps([share.plan_id, share.generation])
    return f"{request.app.state.settings.base_url}/s/{token}"


def remember_view(request: Request, db: Session, plan_id: int) -> RedirectResponse:
    """Resume a normal link after authentication. It conveys no invitation or rights."""
    session = request.state.session
    params = {}
    raw = request.query_params.get("day", "")
    try:
        if date.fromisoformat(raw).isoformat() == raw:
            params["day"] = raw
    except ValueError:
        pass
    if request.query_params.get("view") == "timeline":
        params["view"] = "timeline"
    session.data["return_plan"] = plan_id
    session.data["return_view"] = "?" + urlencode(params) if params else ""
    db.commit()
    return RedirectResponse("/", 303)


def exchange(request: Request, db: Session, token: str) -> RedirectResponse:
    try:
        plan_id, generation = _serializer(request).loads(token)
    except BadData:
        raise HTTPException(404) from None
    share = db.get(Share, plan_id)
    if not share or not share.active or share.generation != generation:
        raise HTTPException(404)
    session = request.state.session
    session.data.pop("return_plan", None)
    session.data["invitation_view"] = day_query(request, db.get_one(Plan, share.plan_id))
    session.data["invitation"] = share.plan_id
    session.data["generation"] = share.generation
    if session.account_id is None:
        db.commit()
        return RedirectResponse("/", 303)
    return continue_after_login(request, db, db.get_one(Account, session.account_id))


def continue_after_login(request: Request, db: Session, account: Account) -> RedirectResponse:
    session = request.state.session
    if not account.username or not account.full_name:
        db.commit()
        return RedirectResponse("/profile", 303)
    plan_id = session.data.get("invitation")
    if plan_id is None:
        target = session.data.pop("return_plan", None)
        query = session.data.pop("return_view", "")
        db.commit()
        if target:
            return RedirectResponse(f"/plans/{target}{query}", 303)
        return RedirectResponse("/plans", 303)
    plan = db.get(Plan, plan_id)
    share = db.get(Share, plan_id)
    if (
        not plan
        or not share
        or not share.active
        or share.generation != session.data.get("generation")
    ):
        session.data.pop("invitation", None)
        session.data.pop("generation", None)
        db.commit()
        raise HTTPException(404)
    query = session.data.pop("invitation_view", "")
    access = db.get(Membership, (account.id, plan.id))
    if plan.owner_id == account.id:
        destination = f"/plans/{plan.id}"
    elif access and access.status == "joined":
        destination = f"/read/{plan.id}"
    else:
        db.commit()
        return RedirectResponse(f"/join/{plan.id}{query}", 303)
    session.data.pop("invitation", None)
    session.data.pop("generation", None)
    db.commit()
    return RedirectResponse(destination + query, 303)


def reader_plan(
    request: Request, db: Session, plan_id: int, *, lock: bool = False
) -> tuple[Plan, Share]:
    account = require_profile(request, db)
    plan = db.get(Plan, plan_id, with_for_update=lock)
    share = db.get(Share, plan_id)
    grant = db.get(Membership, (account.id, plan_id))
    if not plan or not share or not grant or grant.status != "joined":
        raise HTTPException(404)
    return plan, share
