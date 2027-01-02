from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

import httpx2 as httpx
from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, StringConstraints, TypeAdapter, ValidationError
from sqlalchemy.dialects.postgresql import insert

from roamigo.accounts.auth import SignedIn, limit, new_session, normalize_username
from roamigo.accounts.models import Account, UsernameClaim
from roamigo.db import DB
from roamigo.settings import Settings
from roamigo.sharing.access import continue_after_login
from roamigo.ui import render

router = APIRouter()

FullName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]*$"
    ),
]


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


def sign_in_form(request: Request, template: str, email: str = "", error: str = "") -> Response:
    settings: Settings = request.app.state.settings
    local_app = urlsplit(settings.base_url).hostname in {"127.0.0.1", "localhost", "::1"}
    local_auth = settings.auth_url in {"http://127.0.0.1:9999", "http://localhost:9999"}
    inbox = None
    if local_app and local_auth:
        inbox = settings.mailpit_url or "http://127.0.0.1:8025"
    return render(request, template, 422 if error else 200, email=email, error=error, inbox=inbox)


@router.get("/")
def home(request: Request) -> Response:
    if request.state.session.account_id:
        return RedirectResponse("/plans", 303)
    return sign_in_form(request, "accounts/login.html")


@router.post("/login")
def login(request: Request, db: DB, email: Annotated[str, Form()] = "") -> Response:
    limit(request, db, "login", 10)
    try:
        email = TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        return sign_in_form(request, "accounts/login.html", email, "Enter a valid email address.")
    response = auth_post(request, "otp", email=email)
    if not response.is_success:
        return sign_in_form(
            request,
            "accounts/login.html",
            email,
            "We couldn’t send a code. Check your email address and try again.",
        )
    request.state.session.data["pending_email"] = email
    db.commit()
    return RedirectResponse("/verify", 303)


@router.get("/verify")
def verify_form(request: Request) -> Response:
    if not (email := request.state.session.data.get("pending_email")):
        return RedirectResponse("/", 303)
    return sign_in_form(request, "accounts/code.html", str(email))


@router.post("/verify")
def verify(request: Request, db: DB, code: Annotated[str, Form()] = "") -> Response:
    limit(request, db, "verify", 10)
    session = request.state.session
    if not (email := session.data.get("pending_email")):
        raise HTTPException(401)
    result = auth_post(request, "verify", email=email, token=code.strip(), type="email")
    if not result.is_success:
        return sign_in_form(
            request,
            "accounts/code.html",
            email,
            "That code didn’t work. Check the latest code or request a new one.",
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
    assert account_id is not None
    pending = {
        k: session.data[k]
        for k in (
            "invitation",
            "generation",
            "invitation_view",
            "return_plan",
            "return_view",
        )
        if k in session.data
    }
    db.delete(session)
    new_session(request, db, account_id)
    request.state.session.data.update(pending)
    return continue_after_login(request, db, db.get_one(Account, account_id))


@router.post("/logout")
def logout(request: Request, db: DB) -> Response:
    db.delete(request.state.session)
    db.commit()
    response = RedirectResponse("/", 303)
    response.delete_cookie("roamigo")
    return response


@router.get("/profile")
def profile(request: Request, owner: SignedIn) -> Response:
    return render(
        request,
        "accounts/profile.html",
        account=owner,
        full_name=owner.full_name or owner.display_name,
        username=f"@{owner.username}" if owner.username else "",
        saved=request.query_params.get("saved") == "1",
    )


@router.post("/profile")
def save_profile(
    request: Request,
    db: DB,
    owner: SignedIn,
    full_name: Annotated[str, Form()] = "",
    username: Annotated[str, Form()] = "",
) -> Response:
    def invalid(field: str, message: str, status: int = 422) -> Response:
        return render(
            request,
            "accounts/profile.html",
            status,
            account=owner,
            username=username,
            full_name=full_name,
            field=field,
            error=message,
        )

    try:
        name = TypeAdapter(FullName).validate_python(full_name)
    except ValidationError:
        return invalid("full_name", "Enter your name on one line, up to 80 characters.")
    try:
        handle = normalize_username(username)
    except ValidationError:
        return invalid("username", "Use 3–30 letters (a–z), numbers or underscores.")

    if handle != owner.username:
        # Invitations use only the active handle. A saved copy must never address a stranger.
        claim = insert(UsernameClaim).values(username=handle, account_id=owner.id)
        db.execute(claim.on_conflict_do_nothing(index_elements=[UsernameClaim.username]))
        if db.get_one(UsernameClaim, handle).account_id != owner.id:
            return invalid("username", "That username is taken. Choose another.", 409)

    first = not owner.full_name
    owner.full_name = name
    owner.display_name = None
    owner.username = handle
    if first:
        return continue_after_login(request, db, owner)
    db.commit()
    return RedirectResponse("/profile?saved=1", 303)
