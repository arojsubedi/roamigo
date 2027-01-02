from datetime import UTC, date, datetime, time
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from roamigo.db import Base


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint(
            "(start_date IS NULL AND end_date IS NULL) OR "
            "(start_date IS NOT NULL AND end_date IS NOT NULL AND start_date <= end_date)",
            name="ordered_plan_dates",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    note: Mapped[str] = mapped_column(String(4000))
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    revision: Mapped[int] = mapped_column(default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    def in_range(self, day: date) -> bool:
        return (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date <= day <= self.end_date
        )

    def touch(self) -> None:
        self.revision += 1
        self.updated_at = datetime.now(UTC)


def interval(start: time | None, end: time | None) -> str:
    """Display only a known, positive same-day interval."""
    if start is None or end is None or end <= start:
        return ""
    hours, minutes = divmod((end.hour - start.hour) * 60 + end.minute - start.minute, 60)
    return " ".join(
        filter(None, [f"{hours} hr" if hours else "", f"{minutes} min" if minutes else ""])
    )


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("start_time IS NULL OR day IS NOT NULL", name="time_requires_day"),
        CheckConstraint(
            "end_time IS NULL OR (start_time IS NOT NULL AND end_time > start_time)",
            name="ordered_item_times",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    place: Mapped[str] = mapped_column(String(300))
    details: Mapped[str] = mapped_column(String(4000))
    day: Mapped[date | None]
    start_time: Mapped[time | None]
    end_time: Mapped[time | None]

    @property
    def duration(self) -> str:
        return interval(self.start_time, self.end_time)

    @property
    def hours(self) -> str:
        if not self.start_time:
            return ""
        start = self.start_time.strftime("%H:%M")
        return f"{start}–{self.end_time:%H:%M}" if self.end_time else start


class Creation(Base):
    """Keep a receipt even after deletion so a delayed retry cannot recreate a plan."""

    __tablename__ = "plan_creations"
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    operation: Mapped[str] = mapped_column(String(32), primary_key=True)
    submission_id: Mapped[UUID] = mapped_column(primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("plans.id", ondelete="SET NULL"), index=True
    )


class PlanArchive(Base):
    __tablename__ = "plan_archives"

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
    )


class DayNote(Base):
    __tablename__ = "day_notes"

    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(primary_key=True)
    note: Mapped[str] = mapped_column(String(4000))
