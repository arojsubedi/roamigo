import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import Mapped, mapped_column

from roamigo.db import Base

LIFETIME = timedelta(days=14)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject: Mapped[UUID] = mapped_column(unique=True)
    email: Mapped[str]
    username: Mapped[str | None] = mapped_column(String(30), unique=True)
    full_name: Mapped[str | None] = mapped_column(String(80))
    display_name: Mapped[str | None] = mapped_column(String(80))


class UsernameClaim(Base):
    """Retired usernames can be reclaimed only by the same account."""

    __tablename__ = "username_claims"
    username: Mapped[str] = mapped_column(String(30), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))


class BrowserSession(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(primary_key=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    csrf: Mapped[str] = mapped_column(default=lambda: secrets.token_urlsafe(32))
    data: Mapped[dict[str, str | int]] = mapped_column(MutableDict.as_mutable(JSON), default=dict)
    expires: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, default=lambda: datetime.now(UTC) + LIFETIME
    )


class RateWindow(Base):
    __tablename__ = "rate_windows"

    key: Mapped[str] = mapped_column(primary_key=True)
    minute: Mapped[int] = mapped_column(primary_key=True)
    count: Mapped[int]
