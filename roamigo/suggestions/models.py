from datetime import date
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from roamigo.db import Base


class Idea(Base):
    __tablename__ = "ideas"
    __table_args__ = (
        UniqueConstraint("plan_id", "generation", "submission_id"),
        CheckConstraint("state IN ('open', 'dismissed', 'adopted')"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"))
    author_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    generation: Mapped[int]
    submission_id: Mapped[UUID]
    day: Mapped[date | None]
    # The live link clears on deletion. Only the original ID participates in retry checks.
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), index=True
    )
    submitted_item_id: Mapped[int | None]
    message: Mapped[str]
    sender: Mapped[str]
    state: Mapped[str] = mapped_column(default="open")
