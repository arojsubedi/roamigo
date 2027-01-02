from datetime import UTC, datetime, timedelta
from hashlib import sha256
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from roamigo.accounts.models import Account, BrowserSession
from roamigo.main import create_app
from roamigo.settings import Settings
from tests.helpers import form


def test_post_requires_own_csrf_and_valid_session(
    client: TestClient, anonymous: TestClient, db: Session
) -> None:
    url = "/plans/new"
    draft = form(client.get(url)) | {"title": "Private"}
    assert client.post(url, data={"title": "Bad"}).status_code == 403
    wrong = form(anonymous.get("/"))["csrf"]
    assert client.post(url, data=draft | {"csrf": wrong}).status_code == 403
    assert anonymous.post(url, data=draft | {"csrf": wrong}).status_code == 401
    assert "Private" not in client.get("/plans").text
    key = sha256(client.cookies["roamigo"].encode()).hexdigest()
    session = db.get(BrowserSession, key)
    assert session is not None
    session.expires = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert client.post(url, data=draft).status_code == 401
    assert client.get("/plans").headers["location"] == "/"


def test_signed_out_cookie_cannot_be_reused(app: FastAPI, client: TestClient) -> None:
    stale = TestClient(app, follow_redirects=False)
    stale.cookies.update(client.cookies)
    assert stale.get("/plans").status_code == 200
    assert client.post("/logout", data=form(client.get("/plans"), "/logout")).status_code == 303
    assert stale.get("/plans").headers["location"] == "/"


def test_transport_and_private_headers(settings: Settings) -> None:
    secure = settings.model_copy(update={"base_url": "https://roamigo.example"})
    with TestClient(create_app(secure), base_url=secure.base_url) as client:
        assert client.get("http://roamigo.example/").status_code == 400
        assert client.get("/ready").status_code == 200
        page = client.get("/")
        cookie = page.headers["set-cookie"].lower()
        assert all(flag in cookie for flag in ("secure", "httponly", "samesite=lax"))
        assert "no-store" in page.headers["cache-control"]
        assert page.headers["referrer-policy"] == "no-referrer"


def test_invalid_email_is_rate_limited(anonymous: TestClient) -> None:
    data = form(anonymous.get("/")) | {"email": "incomplete"}
    with patch("roamigo.accounts.auth.time") as clock:
        clock.time.return_value = 3600
        for _ in range(10):
            assert anonymous.post("/login", data=data).status_code == 422
        assert anonymous.post("/login", data=data).status_code == 429


def test_profile_edits_require_a_name_and_cannot_change_email(
    client: TestClient, other_client: TestClient, anonymous: TestClient, db: Session
) -> None:
    assert anonymous.get("/profile").headers["location"] == "/"
    profile = client.get("/profile")
    key = sha256(client.cookies["roamigo"].encode()).hexdigest()
    session = db.get(BrowserSession, key)
    assert session is not None
    owner = db.get(Account, session.account_id)
    assert owner is not None
    email = owner.email
    csrf = form(profile) | {"username": owner.username}
    assert client.post("/profile", data={"full_name": "Missing CSRF"}).status_code == 403
    response = client.post(
        "/profile",
        data={
            **csrf,
            "full_name": "  Jīn & Maya  ",
            "email": "fake@example.com",
            "account_id": "-1",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "Profile saved." in response.text
    assert 'value="Jīn &amp; Maya"' in response.text
    assert email in response.text and "fake@example.com" not in response.text
    other = other_client.get("/profile")
    assert "Jīn" not in other.text and email not in other.text

    for invalid in ("x" * 81, "Two\nlines", "Nul\x00"):
        rejected = client.post("/profile", data={**csrf, "full_name": invalid})
        assert rejected.status_code == 422
        assert 'aria-invalid="true"' in rejected.text
    db.refresh(owner)
    assert owner.full_name == "Jīn & Maya"
    assert client.post("/profile", data={**csrf, "full_name": "  "}).status_code == 422
    db.refresh(owner)
    assert owner.full_name == "Jīn & Maya"


def test_mailpit_guidance_only_with_local_app_and_auth(settings: Settings) -> None:
    local = settings.model_copy(
        update={
            "base_url": "http://localhost:8000",
            "auth_url": "http://127.0.0.1:9999",
            "mailpit_url": "http://localhost:8025",
        }
    )
    for config, show_inbox in [
        (local, True),
        (local.model_copy(update={"auth_url": "https://auth.example"}), False),
        (local.model_copy(update={"base_url": "https://roamigo.example"}), False),
    ]:
        with TestClient(create_app(config), base_url=config.base_url) as visitor:
            page = visitor.get("/")
            assert ('href="http://localhost:8025"' in page.text) == show_inbox
            with patch("roamigo.accounts.routes.auth_post") as send:
                send.return_value.is_success = True
                response = visitor.post("/login", data={**form(page), "email": "maya@example.com"})
            assert response.status_code == 200
            assert ("Check Mailpit" in response.text) == show_inbox
            assert ('href="http://localhost:8025"' in response.text) == show_inbox


def test_username_is_required_unique_and_editable(app: FastAPI, client: TestClient) -> None:
    from conftest import signed_in
    from tests.helpers import username

    pending = signed_in(app, "new", complete=False)
    assert pending.get("/plans").headers["location"] == "/profile"
    data = form(pending.get("/profile")) | {"full_name": "Ari"}
    assert pending.post("/plans/new", data=data | {"title": "Draft"}).status_code == 403
    for invalid in ("", "a", "a b", "name@example.com", "a" * 31):
        assert pending.post("/profile", data=data | {"username": invalid}).status_code == 422
    duplicate = username(client).upper()
    taken = pending.post("/profile", data=data | {"username": duplicate})
    assert taken.status_code == 409 and "taken" in taken.text
    name = duplicate[:8] + "_new"
    assert pending.post("/profile", data=data | {"username": name}).status_code == 303
    assert username(pending) == name.lower()
    assert pending.post("/profile", data=data | {"username": "another"}).status_code == 303
    assert username(pending) == "@another"
    attempt = form(client.get("/profile")) | {"username": name, "full_name": "Test"}
    assert client.post("/profile", data=attempt).status_code == 409
    assert (
        pending.post(
            "/profile", data=data | {"username": duplicate, "full_name": "Lost"}
        ).status_code
        == 409
    )
    assert username(pending) == "@another" and "Lost" not in pending.get("/profile").text
