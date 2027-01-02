from datetime import date
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, select
from sqlalchemy.orm import Mapped, column_property, mapped_column

from roamigo.accounts.models import Account
from roamigo.db import Base


class Idea(Base):
    __tablename__ = "ideas"
    __table_args__ = (
        UniqueConstraint("plan_id", "submission_id"),
        CheckConstraint("state IN ('open', 'dismissed', 'adopted')"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"))
    author_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    submission_id: Mapped[UUID]
    day: Mapped[date | None]
    # The live link clears on deletion. Only the original ID participates in retry checks.
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), index=True
    )
    submitted_item_id: Mapped[int | None]
    message: Mapped[str]
    author_name = column_property(
        select(Account.full_name).where(Account.id == author_id).scalar_subquery()
    )
    sender: Mapped[str] = mapped_column(default="")
    state: Mapped[str] = mapped_column(default="open")
