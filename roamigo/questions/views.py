from typing import Any, TypedDict

from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from roamigo.sharing.models import Share

from .models import Question


def shared_questions(db: Session, share: Share) -> list[Row[Any]]:
    return list(
        db.execute(
            select(
                Question.asker,
                Question.message,
                Question.submitted_at,
                Question.answer,
                Question.answered_at,
            )
            .where(
                Question.plan_id == share.plan_id,
                Question.generation == share.generation,
                Question.author_id.is_not(None),
                Question.closed.is_(False),
            )
            .order_by(Question.submitted_at.desc())
        )
    )


class OwnerQuestions(TypedDict):
    pending: list[Question]
    answers: list[Question]
    previous: list[Question]


def owner_questions(db: Session, plan_id: int) -> OwnerQuestions:
    share = db.get(Share, plan_id)
    groups: OwnerQuestions = {"pending": [], "answers": [], "previous": []}
    if share:
        query = (
            select(Question)
            .where(Question.plan_id == plan_id, Question.closed.is_(False))
            .order_by(Question.answered_at.desc(), Question.id.desc())
        )
        for question in db.scalars(query):
            if question.author_id is None or question.generation != share.generation:
                groups["previous"].append(question)
            elif question.answered_at:
                groups["answers"].append(question)
            else:
                groups["pending"].append(question)
    return groups
