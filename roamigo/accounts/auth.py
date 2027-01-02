import secrets
import time
from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from pydantic import StringConstraints, TypeAdapter
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from roamigo.accounts.models import Account, BrowserSession, RateWindow
from roamigo.db import DB


def new_session(request: Request, db: Session, account_id: int | None = None) -> None:
    token = secrets.token_urlsafe(32)
    session = BrowserSession(id=sha256(token.encode()).hexdigest(), account_id=account_id)
    db.add(session)
    db.commit()
    request.state.session = session
    request.state.new_cookie = token


def load_session(request: Request, db: DB) -> None:
    token = request.cookies.get("roamigo")
    session = db.get(BrowserSession, sha256(token.encode()).hexdigest()) if token else None
    if session and session.expires > datetime.now(UTC):
        request.state.session = session
    elif request.method == "POST":
        raise HTTPException(401)
    else:
        db.execute(delete(BrowserSession).where(BrowserSession.expires <= datetime.now(UTC)))
        new_session(request, db)
    # Error pages may render after a failed transaction detached the session.
    request.state.signed_in = request.state.session.account_id is not None
    request.state.csrf = request.state.session.csrf


async def check_csrf(request: Request, _: Annotated[None, Depends(load_session)]) -> None:
    if request.method == "POST":
        supplied = (await request.form()).get("csrf")
        if not isinstance(supplied, str) or not secrets.compare_digest(
            supplied.encode(), request.state.session.csrf.encode()
        ):
            raise HTTPException(403)


def require_account(request: Request, db: DB) -> Account:
    account_id = request.state.session.account_id
    if account_id is None:
        raise HTTPException(401)
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(401)
    return account


SignedIn = Annotated[Account, Depends(require_account)]


def require_profile(request: Request, db: DB) -> Account:
    account = require_account(request, db)
    if not account.username or not account.full_name:
        if request.method == "GET":
            raise HTTPException(303, headers={"Location": "/profile"})
        raise HTTPException(403, "Complete your profile before continuing.")
    request.state.account = account
    return account


Owner = Annotated[Account, Depends(require_profile)]


def limit(request: Request, db: Session, action: str, maximum: int) -> None:
    # Count rejected requests too, independently of the business transaction.
    host = request.client.host if request.client else "unknown"
    key = sha256(f"{action}:{host}".encode()).hexdigest()
    minute = int(time.time() // 60)
    statement = insert(RateWindow).values(key=key, minute=minute, count=1)
    increment = statement.on_conflict_do_update(
        index_elements=[RateWindow.key, RateWindow.minute], set_={"count": RateWindow.count + 1}
    ).returning(RateWindow.count)
    count = db.scalar(increment)
    db.execute(delete(RateWindow).where(RateWindow.minute < minute - 1))
    db.commit()
    if count is not None and count > maximum:
        raise HTTPException(429)


Username = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{3,30}$")]


def normalize_username(value: str) -> str:
    return TypeAdapter(Username).validate_python(value.strip().removeprefix("@").lower())
