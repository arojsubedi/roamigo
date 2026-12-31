from hashlib import sha256

from fastapi import HTTPException, Request
from itsdangerous import BadData, URLSafeSerializer
from sqlalchemy.orm import Session

from roamigo.plans.models import Plan
from roamigo.sharing.models import Share


def _serializer(request: Request) -> URLSafeSerializer:
    return URLSafeSerializer(
        request.app.state.settings.secret_key,
        salt="roamigo.share",
        signer_kwargs={"digest_method": sha256},
    )


def link(request: Request, share: Share) -> str:
    token = _serializer(request).dumps([share.plan_id, share.generation])
    return f"{request.app.state.settings.base_url}/s/{token}"


def exchange(request: Request, db: Session, token: str) -> int:
    try:
        plan_id, generation = _serializer(request).loads(token)
    except BadData:
        raise HTTPException(404) from None
    share = db.get(Share, plan_id)
    if not share or not share.active or share.generation != generation:
        raise HTTPException(404)
    request.state.session.data[f"share:{plan_id}"] = generation
    return share.plan_id


def reader_plan(
    request: Request, db: Session, plan_id: int, *, lock: bool = False
) -> tuple[Plan, Share]:
    plan = db.get(Plan, plan_id, with_for_update=lock)
    share = db.get(Share, plan_id)
    grant = request.state.session.data.get(f"share:{plan_id}")
    if not plan or not share or not share.active or share.generation != grant:
        raise HTTPException(404)
    return plan, share
