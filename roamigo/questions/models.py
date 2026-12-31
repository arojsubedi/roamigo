from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, UniqueConstraint, select
from sqlalchemy.orm import Mapped, column_property, mapped_column

from roamigo.accounts.models import Account
from roamigo.db import Base


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("plan_id", "generation", "submission_id"),
        CheckConstraint(
            "(answer IS NULL) = (answered_at IS NULL)",
            name="complete_answer",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"))
    author_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    asker = column_property(
        select(Account.username).where(Account.id == author_id).scalar_subquery()
    )
    generation: Mapped[int]
    submission_id: Mapped[UUID]
    message: Mapped[str]
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    topic: Mapped[str | None]
    answer: Mapped[str | None]
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed: Mapped[bool] = mapped_column(default=False)
