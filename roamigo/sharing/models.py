from uuid import UUID

from sqlalchemy import ForeignKey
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


class SharedAccess(Base):
    """Direct access has no generation. Link access expires on rotation."""

    __tablename__ = "shared_access"

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
    )
    generation: Mapped[int | None]

    def allows(self, share: Share) -> bool:
        return self.generation is None or (share.active and self.generation == share.generation)
