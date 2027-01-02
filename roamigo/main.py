from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path

import httpx2 as httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from starlette.exceptions import HTTPException

from roamigo.accounts import routes as accounts
from roamigo.accounts.auth import check_csrf
from roamigo.accounts.models import LIFETIME
from roamigo.db import DB
from roamigo.plans import routes as plans
from roamigo.questions import routes as questions
from roamigo.settings import Settings
from roamigo.sharing import routes as sharing
from roamigo.suggestions import routes as suggestions
from roamigo.ui import ROOT, render

ERRORS = {
    401: "Your session ended. Sign in again.",
    403: "This form has expired. Reload the page and try again.",
    404: "This plan is unavailable.",
    409: "This has changed. Reload and try again.",
    422: "Check your entries and try again.",
    429: "Too many attempts. Wait a minute and try again.",
    503: "Roamigo is temporarily unavailable. Please try again.",
}


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    secure = config.base_url.startswith("https://")
    migration = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    revision = ScriptDirectory.from_config(migration).get_current_head()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(config.database_url, hide_parameters=True, pool_pre_ping=True)
        app.state.sessions = sessionmaker(engine, expire_on_commit=False)
        headers = {"apikey": config.auth_api_key} if config.auth_api_key else {}
        try:
            with httpx.Client(base_url=config.auth_url, headers=headers, timeout=10) as client:
                app.state.auth = client
                yield
        finally:
            engine.dispose()

    app = FastAPI(lifespan=lifespan, openapi_url=None)
    app.state.settings = config

    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.get("/ready")
    def readiness(db: DB) -> Response:
        if db.scalar(text("SELECT version_num FROM alembic_version")) != revision:
            return PlainTextResponse("Migration required", 503)
        return PlainTextResponse("Ready")

    @app.middleware("http")
    async def protect(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if secure and request.url.scheme != "https":
            return PlainTextResponse("HTTPS required", 400)
        response = await call_next(request)
        if token := getattr(request.state, "new_cookie", None):
            response.set_cookie(
                "roamigo",
                token,
                max_age=int(LIFETIME.total_seconds()),
                httponly=True,
                secure=secure,
                samesite="lax",
            )
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> Response:
        if exc.status_code == 303 and exc.headers and exc.headers.get("Location") == "/profile":
            return RedirectResponse("/profile", 303)
        if exc.status_code == 401 and request.method == "GET":
            return RedirectResponse("/", 303)
        message = ERRORS.get(exc.status_code, "The request could not be completed.")
        if exc.detail and exc.detail != HTTPStatus(exc.status_code).phrase:
            message = exc.detail
        return render(request, "error.html", exc.status_code, message=message, reader=True)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> Response:
        return render(request, "error.html", 422, message=ERRORS[422], reader=True)

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(request: Request, exc: SQLAlchemyError) -> Response:
        return render(request, "error.html", 503, message=ERRORS[503], reader=True)

    for module in (accounts, plans, sharing, suggestions, questions):
        app.include_router(module.router, dependencies=[Depends(check_csrf)])
    return app
