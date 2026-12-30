from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from roamigo.db import Base


class Share(Base):
    __tablename__ = "shares"
    __table_args__ = (
        CheckConstraint("active OR NOT suggestions"),
        CheckConstraint("active OR NOT questions", name="active_questions"),
    )

    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
    )
    generation: Mapped[int]
    active: Mapped[bool]
    suggestions: Mapped[bool]
    questions: Mapped[bool] = mapped_column(default=False)


class ShareChange(Base):
    """Receipts survive replacement and revocation without storing link secrets."""

    __tablename__ = "share_changes"

    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
    )
    submission_id: Mapped[UUID] = mapped_column(primary_key=True)
    generation: Mapped[int]
    action: Mapped[str]
