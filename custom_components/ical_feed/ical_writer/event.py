"""The events of a feed and the time helpers they share."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, tzinfo


@dataclass(slots=True)
class Event:
    """An event as it appears in the feed."""

    uid: str
    start: date | datetime
    end: date | datetime
    summary: str
    description: str | None
    location: str | None
    status: str | None
    color: str | None = None
    rrule: str | None = None
    exdates: list[date | datetime] = field(default_factory=list)
    # The calendar and UID of the series an occurrence belongs to.
    series: tuple[str, str] | None = None
    # The original start of an occurrence, as the calendar reports it.
    recurrence_id: str | None = None
    # The time in its series that a moved or changed occurrence replaces.
    replaces: date | datetime | None = None

    @property
    def duration(self) -> timedelta:
        """Return the length of the event."""
        if isinstance(self.start, datetime) and isinstance(self.end, datetime):
            return self.end - self.start
        return timedelta(days=self.end.toordinal() - self.start.toordinal())

    def same_details(self, other: Event) -> bool:
        """Return whether two events only differ in their time."""
        return (
            self.duration == other.duration
            and self.summary == other.summary
            and self.description == other.description
            and self.location == other.location
            and self.status == other.status
        )


def sort_key(value: date | datetime, time_zone: tzinfo) -> datetime:
    """Return a sortable time; a date starts at midnight in the time zone."""
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time(), time_zone)


def format_utc(value: datetime) -> str:
    """Format a datetime as an RFC 5545 UTC time."""
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
