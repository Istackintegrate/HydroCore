"""UTC time helpers. Timestamps are stored as ISO-8601 UTC strings, which sort correctly as text."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def now_iso() -> str:
    return iso(utcnow())


def ago_iso(**delta: float) -> str:
    return iso(utcnow() - timedelta(**delta))


def local_today(utc_offset_hours: int) -> date:
    """Today's date at the factory, used for business dates (production date, expense date, due date)."""
    return (utcnow() + timedelta(hours=utc_offset_hours)).date()


def local_day_bounds_utc(day: date, utc_offset_hours: int) -> tuple[str, str]:
    """UTC timestamps covering one local calendar day: [start, end)."""
    start = datetime(day.year, day.month, day.day, tzinfo=UTC) - timedelta(hours=utc_offset_hours)
    return iso(start), iso(start + timedelta(days=1))


def local_range_bounds_utc(first: date, last: date, utc_offset_hours: int) -> tuple[str, str]:
    return local_day_bounds_utc(first, utc_offset_hours)[0], local_day_bounds_utc(last, utc_offset_hours)[1]


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
