from datetime import UTC, datetime, timedelta
from hashlib import sha256
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from roamigo.accounts.models import BrowserSession
from roamigo.main import create_app
from roamigo.settings import Settings
from tests.helpers import form


def test_post_requires_own_csrf_and_valid_session(
    client: TestClient, guest: TestClient, db: Session
) -> None:
    url = "/plans/new"
    draft = form(client.get(url)) | {"title": "Private"}
    assert client.post(url, data={"title": "Bad"}).status_code == 403
    wrong = form(guest.get("/"))["csrf"]
    assert client.post(url, data=draft | {"csrf": wrong}).status_code == 403
    assert guest.post(url, data=draft | {"csrf": wrong}).status_code == 401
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


def test_invalid_email_is_rate_limited(guest: TestClient) -> None:
    data = form(guest.get("/")) | {"email": "incomplete"}
    with patch("roamigo.accounts.auth.time") as clock:
        clock.time.return_value = 3600
        for _ in range(10):
            assert guest.post("/login", data=data).status_code == 422
        assert guest.post("/login", data=data).status_code == 429
