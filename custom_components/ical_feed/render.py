"""Write the events of a feed as an iCal document (RFC 5545)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from homeassistant.util import dt as dt_util
from homeassistant.util.color import COLORS, rgb_hex_to_rgb_list

from .event import Event, format_utc

# How often calendar apps should check the feed for changes.
REFRESH_INTERVAL = "PT15M"
# RFC 5545 section 3.1: lines longer than 75 octets must be folded.
_MAX_LINE_OCTETS = 75
# RFC 7986 COLOR takes a CSS color name; HA adds one of its own.
_CSS_COLORS = {name: rgb for name, rgb in COLORS.items() if name != "homeassistant"}


@dataclass(slots=True)
class FeedDocument:
    """The events of a feed, ready to be written as iCal."""

    title: str
    time_zone: str
    color: str | None
    events: list[Event]
    window: tuple[datetime, datetime]

    def render(self, stamp: datetime) -> str:
        """Write the feed, with the moment its contents last changed."""
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Home Assistant//iCal feed//EN",
            "CALSCALE:GREGORIAN",
            f"X-WR-CALNAME:{_escape(self.title)}",
            # Single times are in UTC; this tells apps where the calendar lives.
            f"X-WR-TIMEZONE:{self.time_zone}",
            f"REFRESH-INTERVAL;VALUE=DURATION:{REFRESH_INTERVAL}",
            f"X-PUBLISHED-TTL:{REFRESH_INTERVAL}",
        ]
        if self.color:
            lines.append(f"COLOR:{_css_color(self.color)}")
            lines.append(f"X-APPLE-CALENDAR-COLOR:{self.color}")
        local_series = self.time_zone != "UTC" and any(
            event.rrule and isinstance(event.start, datetime) for event in self.events
        )
        if local_series:
            start, end = self.window
            lines.extend(_vtimezone(self.time_zone, start - timedelta(days=1), end))

        zone = self.time_zone if local_series else None
        for event in self.events:
            lines.extend(_format_event(event, stamp, zone))
        lines.append("END:VCALENDAR")
        return "".join(f"{_fold(line)}\r\n" for line in lines)


def _css_color(hex_color: str) -> str:
    """Return the CSS color name closest to a hex color."""
    red, green, blue = rgb_hex_to_rgb_list(hex_color.removeprefix("#"))
    return min(
        _CSS_COLORS,
        key=lambda name: (
            (_CSS_COLORS[name].r - red) ** 2
            + (_CSS_COLORS[name].g - green) ** 2
            + (_CSS_COLORS[name].b - blue) ** 2
        ),
    )


def _format_event(event: Event, stamp: datetime, time_zone: str | None) -> list[str]:
    """Translate an event into RFC 5545 lines.

    Series and the occurrences that replace one of their times use the local
    time zone when there is one; the times of other events are in UTC.
    """
    zone = time_zone if event.rrule else None
    lines = [
        "BEGIN:VEVENT",
        f"UID:{_escape(event.uid)}",
        f"DTSTAMP:{format_utc(stamp)}",
        _format_time("DTSTART", event.start, zone),
        _format_time("DTEND", event.end, zone),
    ]
    if event.replaces is not None:
        lines.append(_format_time("RECURRENCE-ID", event.replaces, time_zone))
    if event.rrule:
        lines.append(f"RRULE:{event.rrule}")
        lines.extend(_format_time("EXDATE", exdate, zone) for exdate in event.exdates)
    lines.append(f"SUMMARY:{_escape(event.summary)}")
    if event.description:
        lines.append(f"DESCRIPTION:{_escape(event.description)}")
    if event.location:
        lines.append(f"LOCATION:{_escape(event.location)}")
    if event.status:
        lines.append(f"STATUS:{event.status}")
    if event.color:
        lines.append(f"COLOR:{_css_color(event.color)}")
    lines.append("END:VEVENT")
    return lines


def _format_time(name: str, value: date | datetime, time_zone: str | None) -> str:
    """Format a time of an event, in UTC unless a time zone is given."""
    if not isinstance(value, datetime):
        return f"{name};VALUE=DATE:{value.strftime('%Y%m%d')}"
    if time_zone is None:
        return f"{name}:{format_utc(value)}"
    local = dt_util.as_local(value).strftime("%Y%m%dT%H%M%S")
    return f"{name};TZID={time_zone}:{local}"


def _vtimezone(name: str, start: datetime, end: datetime) -> list[str]:
    """Describe the UTC offsets of a time zone between two moments.

    Each offset change in the window is listed, so no rules are needed.
    """
    zone = start.tzinfo
    assert zone is not None
    lines = ["BEGIN:VTIMEZONE", f"TZID:{name}"]
    previous = start
    lines.extend(_vtimezone_part(start, start))
    moment = start
    while moment < end:
        following = moment + timedelta(days=1)
        if following.utcoffset() != moment.utcoffset():
            change = _offset_change(moment, following)
            lines.extend(_vtimezone_part(change, previous))
            previous = change
        moment = following
    lines.append("END:VTIMEZONE")
    return lines


def _offset_change(before: datetime, after: datetime) -> datetime:
    """Return the first moment with the offset of `after`, to the second."""
    low, high = before.astimezone(dt_util.UTC), after.astimezone(dt_util.UTC)
    zone = before.tzinfo
    while high - low > timedelta(seconds=1):
        middle = low + (high - low) / 2
        if middle.astimezone(zone).utcoffset() == before.utcoffset():
            low = middle
        else:
            high = middle
    return high.astimezone(zone)


def _vtimezone_part(moment: datetime, before: datetime) -> Iterable[str]:
    """Describe the offset that starts at a moment."""
    offset_from = before.utcoffset()
    offset_to = moment.utcoffset()
    assert offset_from is not None
    assert offset_to is not None
    kind = "DAYLIGHT" if moment.dst() else "STANDARD"
    # DTSTART is the local time just before the change.
    local_start = (moment.astimezone(dt_util.UTC) + offset_from).replace(tzinfo=None)
    return [
        f"BEGIN:{kind}",
        f"DTSTART:{local_start.strftime('%Y%m%dT%H%M%S')}",
        f"TZOFFSETFROM:{_format_offset(offset_from)}",
        f"TZOFFSETTO:{_format_offset(offset_to)}",
        f"TZNAME:{moment.tzname()}",
        f"END:{kind}",
    ]


def _format_offset(offset: timedelta) -> str:
    """Format a UTC offset like `+0100`."""
    minutes = int(offset.total_seconds()) // 60
    sign = "+" if minutes >= 0 else "-"
    hours, minutes = divmod(abs(minutes), 60)
    return f"{sign}{hours:02}{minutes:02}"


def _escape(text: str) -> str:
    """Escape a text value according to RFC 5545."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\r", "\\n")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> str:
    """Fold a content line into parts of at most 75 octets.

    Continuation lines start with a space, which counts toward their length.
    A multi-byte character is never split.
    """
    if len(line.encode()) <= _MAX_LINE_OCTETS:
        return line
    parts: list[str] = []
    part: list[str] = []
    size = 0
    limit = _MAX_LINE_OCTETS
    for char in line:
        char_size = len(char.encode())
        if size + char_size > limit:
            parts.append("".join(part))
            part, size, limit = [], 0, _MAX_LINE_OCTETS - 1
        part.append(char)
        size += char_size
    parts.append("".join(part))
    return "\r\n ".join(parts)
