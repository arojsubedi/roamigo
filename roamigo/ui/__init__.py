from pathlib import Path
from typing import Any

from fastapi import Request, Response
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=list(ROOT.parent.glob("*/templates")))


def csrf_input(request: Request) -> Markup:
    return Markup('<input type="hidden" name="csrf" value="{}">').format(request.state.session.csrf)


templates.env.globals["csrf_input"] = csrf_input


def render(request: Request, name: str, status_code: int = 200, **context: Any) -> Response:
    session = getattr(request.state, "session", None)
    context["signed_in"] = bool(not context.get("reader") and session and session.account_id)
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def recover_draft(
    request: Request, plan_id: int, fields: dict[str, str], *, reader: bool = False
) -> Response:
    """Show only the submitting user's correction, never the contents of a prior receipt."""
    return render(
        request,
        "recovery.html",
        status_code=409,
        reader=reader,
        destination=f"/read/{plan_id}" if reader else f"/plans/{plan_id}",
        fields=fields,
    )
