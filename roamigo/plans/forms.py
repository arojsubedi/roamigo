from datetime import date, time
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from fastapi import Depends, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, field_validator

ZONES = sorted(available_timezones())


async def _form_data(request: Request) -> dict[str, str]:
    return {k: v for k, v in (await request.form()).items() if isinstance(v, str)}


FormData = Annotated[dict[str, str], Depends(_form_data)]


def field_errors(exc: ValidationError) -> dict[str, str]:
    errors = {}
    for error in exc.errors():
        field = str(error["loc"][0]) if error["loc"] else "form"
        message = error["msg"].removeprefix("Value error, ")
        if error["type"] in {"missing", "string_too_short"}:
            message = "Enter a title." if field == "title" else "Enter a name."
        elif error["type"] == "string_too_long":
            message = f"Use at most {error['ctx']['max_length']} characters."
        elif error["type"].startswith("date"):
            message = "Enter a valid date."
        elif error["type"].startswith("time"):
            message = "Enter a valid time."
        errors[field] = message
    return errors


class Fields(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def reject_nul(cls, value: object) -> object:
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Remove invalid characters.")
        return value

    @field_validator("day", "start_date", "end_date", mode="before", check_fields=False)
    @classmethod
    def parse_day(cls, value: object) -> object:
        if isinstance(value, str):
            try:
                return date.fromisoformat(value) if value else None
            except ValueError:
                raise ValueError("Enter a valid date.") from None
        return value


def validate_zone(value: str | None) -> str | None:
    if not value:
        return None
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Choose a city time zone such as America/Chicago.") from None
    return value


PlanZone = Annotated[str | None, Field(max_length=100), AfterValidator(validate_zone)]


class PlanInput(Fields):
    title: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=4000)
    start_date: date | None = None
    end_date: date | None = None
    zone: PlanZone = None

    def date_error(self) -> str | None:
        if self.end_date is not None:
            if self.start_date is None:
                return "Choose a start date first."
            if self.end_date < self.start_date:
                return "The end date cannot be before the start date."
            if (self.end_date - self.start_date).days >= 366:
                return "Choose a range of 366 days or fewer."
        return None


class ItemInput(Fields):
    name: str = Field(min_length=1, max_length=200)
    place: str = Field(default="", max_length=300)
    details: str = Field(default="", max_length=4000)
    day: date | None = None
    start_time: time | None = None
    zone: PlanZone = None

    @field_validator("start_time", mode="before")
    @classmethod
    def validate_time(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        if not value:
            return None
        try:
            clock = time.fromisoformat(value)
        except ValueError:
            raise ValueError("Enter a valid time.") from None
        if clock.tzinfo or clock.second or clock.microsecond:
            raise ValueError("Enter a local time in hours and minutes.")
        return clock
