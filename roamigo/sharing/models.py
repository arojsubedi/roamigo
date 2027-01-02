from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from roamigo.db import Base


class Share(Base):
    __tablename__ = "shares"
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


class Membership(Base):
    __tablename__ = "shared_access"
    __table_args__ = (
        CheckConstraint("status IN ('invited','joined','removed')", name="membership_status"),
    )

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    status: Mapped[str] = mapped_column(String(10))
    token: Mapped[UUID] = mapped_column(unique=True, server_default=text("gen_random_uuid()"))
