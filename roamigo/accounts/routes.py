from typing import Annotated
from uuid import UUID

import httpx2 as httpx
from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, TypeAdapter, ValidationError
from sqlalchemy.dialects.postgresql import insert

from roamigo.accounts.auth import limit, new_session
from roamigo.accounts.models import Account
from roamigo.db import DB
from roamigo.ui import render

router = APIRouter()


class Identity(BaseModel):
    id: UUID
    email: EmailStr
    email_confirmed_at: str


def auth_post(request: Request, path: str, **data: str) -> httpx.Response:
    try:
        response: httpx.Response = request.app.state.auth.post(path, json=data)
    except httpx.HTTPError:
        raise HTTPException(503) from None
    if response.status_code == 429:
        raise HTTPException(429)
    if response.is_server_error:
        raise HTTPException(503)
    return response


@router.get("/")
def home(request: Request) -> Response:
    if request.state.session.account_id:
        return RedirectResponse("/plans", 303)
    return render(request, "accounts/login.html")


@router.post("/login")
def login(request: Request, db: DB, email: Annotated[str, Form()] = "") -> Response:
    limit(request, db, "login", 10)
    try:
        email = TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        return render(
            request, "accounts/login.html", 422, email=email, error="Enter a valid email address."
        )
    response = auth_post(request, "otp", email=email)
    if not response.is_success:
        return render(
            request,
            "accounts/login.html",
            422,
            email=email,
            error="Check the address and try again.",
        )
    request.state.session.data["pending_email"] = email
    db.commit()
    return RedirectResponse("/verify", 303)


@router.get("/verify")
def verify_form(request: Request) -> Response:
    if not (email := request.state.session.data.get("pending_email")):
        return RedirectResponse("/", 303)
    return render(request, "accounts/code.html", email=email)


@router.post("/verify")
def verify(request: Request, db: DB, code: Annotated[str, Form()] = "") -> Response:
    limit(request, db, "verify", 10)
    session = request.state.session
    if not (email := session.data.get("pending_email")):
        raise HTTPException(401)
    result = auth_post(request, "verify", email=email, token=code.strip(), type="email")
    if not result.is_success:
        return render(
            request,
            "accounts/code.html",
            422,
            email=email,
            error="Check the code or request a new one.",
        )
    try:
        identity = Identity.model_validate(result.json()["user"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(503) from None
    if identity.email.casefold() != email.casefold():
        raise HTTPException(403)

    create = insert(Account).values(subject=identity.id, email=identity.email)
    account_id = db.scalar(
        create.on_conflict_do_update(
            index_elements=[Account.subject], set_={"email": identity.email}
        ).returning(Account.id)
    )
    db.delete(session)
    new_session(request, db, account_id)
    return RedirectResponse("/plans", 303)


@router.post("/logout")
def logout(request: Request, db: DB) -> Response:
    db.delete(request.state.session)
    db.commit()
    response = RedirectResponse("/", 303)
    response.delete_cookie("roamigo")
    return response
