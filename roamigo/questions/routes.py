from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import Field, ValidationError
from sqlalchemy import select

from roamigo.accounts.auth import Owner, limit
from roamigo.db import DB
from roamigo.plans.forms import Fields, FormData, field_errors
from roamigo.plans.service import owned_plan
from roamigo.sharing.access import reader_plan
from roamigo.sharing.models import Share
from roamigo.ui import recover_draft, render

from .models import Question

router = APIRouter()


class Ask(Fields):
    submission_id: UUID
    message: str = Field(min_length=1, max_length=500)


class Answer(Fields):
    answer: str = Field(min_length=1, max_length=1000)


@router.get("/read/{plan_id}/ask")
@router.post("/read/{plan_id}/ask")
def ask(request: Request, db: DB, plan_id: int, form: FormData) -> Response:
    posting = request.method == "POST"
    if posting:
        limit(request, db, "ask", 30)
    plan, share = reader_plan(request, db, plan_id, lock=posting)
    if posting and form.get("generation") != str(share.generation):
        raise HTTPException(404)

    def editor(status: int = 200, errors: dict[str, str] | None = None) -> Response:
        return render(
            request,
            "questions/ask.html",
            status,
            reader=True,
            title=plan.title,
            plan_id=plan_id,
            generation=share.generation,
            closed=not share.questions,
            values=form if posting else {"submission_id": uuid4()},
            errors=errors or {},
        )

    if not share.questions:
        return editor(403)
    if not posting:
        return editor()
    try:
        draft = Ask.model_validate(form)
    except ValidationError as exc:
        errors = field_errors(exc)
        if "submission_id" in errors:
            raise HTTPException(422) from None
        return editor(422, errors)

    redirect = RedirectResponse(f"/read/{plan.id}?asked=1", 303)
    receipt = db.scalar(
        select(Question).where(
            Question.plan_id == plan_id,
            Question.generation == share.generation,
            Question.submission_id == draft.submission_id,
        )
    )
    if receipt:
        if receipt.author_id != request.state.account.id or receipt.message != draft.message:
            return recover_draft(request, plan.id, {"Question": draft.message}, reader=True)
    else:
        db.add(
            Question(
                author_id=request.state.account.id,
                plan_id=plan_id,
                generation=share.generation,
                **draft.model_dump(),
            )
        )
        db.commit()
    return redirect


@router.get("/plans/{plan_id}/questions/{question_id}")
@router.post("/plans/{plan_id}/questions/{question_id}")
def review(
    request: Request, db: DB, owner: Owner, plan_id: int, question_id: int, form: FormData
) -> Response:
    posting = request.method == "POST"
    plan = owned_plan(db, owner.id, plan_id, lock=posting)
    question = db.scalar(
        select(Question).where(Question.id == question_id, Question.plan_id == plan_id)
    )
    if question is None or question.author_id is None:
        raise HTTPException(404)
    share = db.get(Share, plan_id)
    current = share and share.generation == question.generation

    def editor(
        status: int = 200, errors: dict[str, str] | None = None, problem: str = ""
    ) -> Response:
        return render(
            request,
            "questions/review.html",
            status,
            plan=plan,
            question=question,
            values=form,
            errors=errors or {},
            problem=problem,
            conflict=status == 409 and not problem,
        )

    if not current or question.closed:
        return editor(409, problem="This question is no longer open on the current link.")
    if not posting:
        return editor()

    destination = RedirectResponse(f"/plans/{plan.id}#questions", 303)
    action = form.get("action")
    if action == "publish":
        if not question.answered_at and form.get("revision") != str(plan.revision):
            return editor(409)
        try:
            draft = Answer.model_validate(form)
        except ValidationError as exc:
            return editor(422, field_errors(exc))
        if question.answered_at:
            if draft.answer == question.answer:
                return destination
            return editor(409, problem="Another answer has already been published.")
        question.answer = draft.answer
        question.answered_at = datetime.now(UTC)
    elif action == ("withdraw" if question.answered_at else "dismiss"):
        question.closed = True
    else:
        return editor(409, problem="This question changed. Check the plan before continuing.")
    db.commit()
    return destination
