from collections.abc import Iterator
from uuid import uuid4

import httpx2 as httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from roamigo.main import create_app
from roamigo.settings import Settings
from tests.helpers import form


@pytest.fixture(scope="session")
def settings() -> Iterator[Settings]:
    config = Settings()
    schema = "test_" + uuid4().hex
    engine = create_engine(config.database_url)
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        url = make_url(config.database_url).update_query_dict(
            {"options": f"-csearch_path={schema}"}
        )
        config.database_url = url.render_as_string(hide_password=False)
        migration = Config("alembic.ini")
        migration.attributes["database_url"] = config.database_url
        command.upgrade(migration, "head")
        yield config
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


@pytest.fixture
def app(settings: Settings) -> Iterator[FastAPI]:
    application = create_app(settings)
    with TestClient(application):
        yield application


@pytest.fixture
def db(app: FastAPI) -> Iterator[Session]:
    with app.state.sessions() as session:
        yield session


@pytest.fixture
def anonymous(app: FastAPI) -> TestClient:
    return TestClient(app, follow_redirects=False, client=(str(uuid4()), 50000))


def signed_in(app: FastAPI, prefix: str, *, complete: bool = True) -> TestClient:
    client = TestClient(app, follow_redirects=False, client=(str(uuid4()), 50000))
    email = f"{uuid4()}@example.com"
    subject = str(uuid4())

    def provider(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"user": {"email": email, "id": subject, "email_confirmed_at": "2026-01-01"}}
        )

    original = app.state.auth
    with httpx.Client(
        base_url="https://identity.test", transport=httpx.MockTransport(provider)
    ) as fake:
        app.state.auth = fake
        try:
            assert (
                client.post("/login", data={**form(client.get("/")), "email": email}).status_code
                == 303
            )
            assert (
                client.post(
                    "/verify", data={**form(client.get("/verify")), "code": "123456"}
                ).status_code
                == 303
            )
        finally:
            app.state.auth = original
    if complete:
        data = form(client.get("/profile")) | {
            "username": prefix + uuid4().hex[:12],
            "full_name": prefix.title() + " Lee",
        }
        assert client.post("/profile", data=data).headers["location"] == "/plans"
    return client


@pytest.fixture
def guest(app: FastAPI) -> TestClient:
    return signed_in(app, "jin")


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return signed_in(app, "maya")


@pytest.fixture
def other_client(app: FastAPI) -> TestClient:
    return signed_in(app, "sam")
