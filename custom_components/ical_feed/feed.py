"""Generate the iCal document of a feed."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from dateutil.rrule import rrulestr
from homeassistant.components.calendar import CalendarEvent, CalendarEventStatus
from homeassistant.components.calendar.const import (
    DATA_COMPONENT as CALENDAR_DATA_COMPONENT,
)
from homeassistant.components.calendar.const import DOMAIN as CALENDAR_DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util.color import COLORS, rgb_hex_to_rgb_list

from .const import (
    CONF_CALENDARS,
    CONF_EVENT_TYPES,
    CONF_FUTURE_DAYS,
    CONF_PAST_DAYS,
    CONF_PRIVATE,
    CONF_SHOW_CALENDAR,
    CONF_SKIP_TENTATIVE,
    EventTypes,
)
from .models import ICalFeedConfigEntry

_LOGGER = logging.getLogger(__name__)

# How often calendar apps should check the feed for changes.
REFRESH_INTERVAL = "PT15M"
# RFC 5545 section 3.1: lines longer than 75 octets must be folded.
_MAX_LINE_OCTETS = 75
# RFC 7986 COLOR takes a CSS color name; HA adds one of its own.
_CSS_COLORS = {name: rgb for name, rgb in COLORS.items() if name != "homeassistant"}


@dataclass(slots=True)
class _Event:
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
        return _sort_key(self.end) - _sort_key(self.start)

    def same_details(self, other: _Event) -> bool:
        """Return whether two events only differ in their time."""
        return (
            self.duration == other.duration
            and self.summary == other.summary
            and self.description == other.description
            and self.location == other.location
            and self.status == other.status
        )


@dataclass(slots=True)
class FeedDocument:
    """The events of a feed, ready to be written as iCal."""

    title: str
    time_zone: str
    color: str | None
    events: list[_Event]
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


async def async_collect_feed(
    hass: HomeAssistant, entry: ICalFeedConfigEntry
) -> FeedDocument:
    """Collect the events of the calendars of a feed."""
    options = entry.options
    # Whole days keep the feed the same all day, so apps can reuse it.
    today = dt_util.start_of_local_day()
    start = today - timedelta(days=options[CONF_PAST_DAYS])
    end = today + timedelta(days=options[CONF_FUTURE_DAYS] + 1)

    component = hass.data.get(CALENDAR_DATA_COMPONENT)
    entities = [
        (entity_id, entity)
        for entity_id in options[CONF_CALENDARS]
        if component is not None and (entity := component.get_entity(entity_id))
    ]
    results = await asyncio.gather(
        *(entity.async_get_events(hass, start, end) for _, entity in entities),
        return_exceptions=True,
    )

    colors = _calendar_colors(hass, [entity_id for entity_id, _ in entities])
    # Event colors only tell calendars apart in a feed of several.
    event_colors = len(entities) > 1
    unavailable = entry.runtime_data.unavailable
    events: list[_Event] = []
    for (entity_id, _), result in zip(entities, results, strict=True):
        if isinstance(result, BaseException):
            if not isinstance(result, Exception):
                raise result
            # One broken calendar must not take the other calendars down.
            if entity_id not in unavailable:
                unavailable.add(entity_id)
                _LOGGER.info("Calendar %s is unavailable: %s", entity_id, result)
            continue
        if entity_id in unavailable:
            unavailable.discard(entity_id)
            _LOGGER.info("Calendar %s is available again", entity_id)
        state = hass.states.get(entity_id)
        name = state.name if state else entity_id
        color = colors.get(entity_id) if event_colors else None
        events.extend(
            _feed_event(
                entity_id,
                name,
                event,
                color,
                private=options[CONF_PRIVATE],
                show_calendar=options[CONF_SHOW_CALENDAR],
            )
            for event in result
            if _included(event, options[CONF_EVENT_TYPES], options[CONF_SKIP_TENTATIVE])
        )

    events = _combine_series(events, dt_util.get_default_time_zone())
    events.sort(key=lambda event: _sort_key(event.start))

    # Calendars can share an event; a feed may hold each one only once.
    seen: set[tuple[str, date | datetime | None]] = set()
    unique: list[_Event] = []
    for event in events:
        if (key := (event.uid, event.replaces)) not in seen:
            seen.add(key)
            unique.append(event)

    _LOGGER.debug("Feed %s has %s events", entry.title, len(unique))
    return FeedDocument(
        title=entry.title,
        time_zone=hass.config.time_zone,
        color=next(iter(colors.values()), None),
        events=unique,
        window=(start, end),
    )


def _included(event: CalendarEvent, event_types: str, skip_tentative: bool) -> bool:
    """Return whether the filters of the feed let an event through."""
    if skip_tentative and event.status is CalendarEventStatus.TENTATIVE:
        return False
    match event_types:
        case EventTypes.TIMED:
            return not event.all_day
        case EventTypes.ALL_DAY:
            return event.all_day
    return True


def _calendar_colors(hass: HomeAssistant, entity_ids: list[str]) -> dict[str, str]:
    """Return the colors chosen for the calendars in Home Assistant."""
    registry = er.async_get(hass)
    colors: dict[str, str] = {}
    for entity_id in entity_ids:
        if (
            (registry_entry := registry.async_get(entity_id))
            and (calendar_options := registry_entry.options.get(CALENDAR_DOMAIN))
            and (color := calendar_options.get("color"))
        ):
            colors[entity_id] = color.upper()
    return colors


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


def _feed_event(
    entity_id: str,
    calendar_name: str,
    event: CalendarEvent,
    color: str | None,
    *,
    private: bool,
    show_calendar: bool,
) -> _Event:
    """Apply the feed options to a calendar event."""
    if private:
        # Only show that the calendar is busy.
        summary, description, location = calendar_name, None, None
    else:
        summary = event.summary
        if show_calendar:
            summary = f"[{calendar_name}] {summary}"
        description, location = event.description, event.location
    return _Event(
        uid=_event_uid(entity_id, event),
        start=event.start,
        end=event.end,
        summary=summary,
        description=description,
        location=location,
        status=event.status.value.upper() if event.status else None,
        color=color,
        rrule=event.rrule,
        series=(
            (entity_id, event.uid)
            if event.uid and event.recurrence_id and event.rrule
            else None
        ),
        recurrence_id=event.recurrence_id,
    )


def _event_uid(entity_id: str, event: CalendarEvent) -> str:
    """Return a UID that is unique for every event in the feed."""
    if event.uid:
        # Each occurrence of a recurring event shares the UID of the series.
        if event.recurrence_id:
            return f"{event.uid}-{event.recurrence_id}"
        return event.uid
    source = f"{entity_id}-{event.start.isoformat()}-{event.summary}"
    return hashlib.sha256(source.encode()).hexdigest()


def _combine_series(events: list[_Event], time_zone: tzinfo) -> list[_Event]:
    """Publish the occurrences of a recurring event as one series.

    Calendars return each occurrence separately. Occurrences that follow the
    rule of their series become one event with an RRULE, ending at the last
    occurrence in the feed. A moved or changed occurrence replaces its time
    in the series with a RECURRENCE-ID, and times without an occurrence
    become an EXDATE. So the feed holds exactly the occurrences the calendar
    returned.
    """
    groups: dict[tuple[str, str, str], list[_Event]] = {}
    single: list[_Event] = []
    for event in events:
        if event.series and event.rrule:
            groups.setdefault((*event.series, event.rrule), []).append(event)
        else:
            single.append(_without_rule(event))

    for (_, series_uid, rule), occurrences in groups.items():
        occurrences.sort(key=lambda event: _sort_key(event.start))
        if (series := _series(series_uid, rule, occurrences, time_zone)) is None:
            single.extend(_without_rule(occurrence) for occurrence in occurrences)
            continue
        master, others = series
        single.append(master)
        for occurrence in others:
            _without_rule(occurrence)
            if (slot := _replaced_slot(occurrence, master.exdates, time_zone)) is None:
                single.append(occurrence)
                continue
            master.exdates.remove(slot)
            occurrence.uid = series_uid
            occurrence.replaces = slot
            single.append(occurrence)
    return single


def _series(
    series_uid: str, rule: str, occurrences: list[_Event], time_zone: tzinfo
) -> tuple[_Event, list[_Event]] | None:
    """Return the series event and the occurrences it does not cover.

    The series starts at an occurrence that follows the rule: DTSTART always
    counts as an occurrence, so a moved first occurrence cannot be it.
    """
    # The feed shows a window: the series ends at its last occurrence in it.
    parts = [
        part
        for part in rule.removeprefix("RRULE:").split(";")
        if part and not part.upper().startswith(("COUNT=", "UNTIL="))
    ]
    rule = ";".join(parts)
    by_time = {_expansion_time(event.start, time_zone): event for event in occurrences}
    end = _expansion_time(occurrences[-1].start, time_zone)
    for first in occurrences[:-1]:
        dtstart = _expansion_time(first.start, time_zone)
        # Calendar events only hold rules that dateutil parses.
        expected = rrulestr(rule, dtstart=dtstart).between(dtstart, end, inc=True)
        if not expected or expected[0] != dtstart:
            continue
        all_day = not isinstance(first.start, datetime)
        covered: list[_Event] = []
        exdates: list[date | datetime] = []
        for slot in expected:
            occurrence = by_time.get(slot)
            if occurrence is not None and occurrence.same_details(first):
                covered.append(occurrence)
            else:
                exdates.append(slot.date() if all_day else slot)
        if len(covered) >= 2:
            break
    else:
        return None

    last = covered[-1].start
    until = (
        last.strftime("%Y%m%d") if not isinstance(last, datetime) else _format_utc(last)
    )
    master = _Event(
        uid=series_uid,
        start=dtstart.date() if all_day else dtstart,
        end=(dtstart.date() if all_day else dtstart) + first.duration,
        summary=first.summary,
        description=first.description,
        location=first.location,
        status=first.status,
        rrule=f"{rule};UNTIL={until}",
        # Times after the last covered occurrence fall outside the rule.
        exdates=[slot for slot in exdates if _sort_key(slot) < _sort_key(last)],
    )
    covered_ids = {id(event) for event in covered}
    return master, [event for event in occurrences if id(event) not in covered_ids]


def _replaced_slot(
    occurrence: _Event, exdates: list[date | datetime], time_zone: tzinfo
) -> date | datetime | None:
    """Return the time in the series that a moved occurrence replaces.

    Calendars report the original start as a recurrence ID, like `20261221`,
    `20261221T083000` in local or UTC time, or `20261221T073000Z`.
    """
    recurrence_id = occurrence.recurrence_id or ""
    candidates: list[date | datetime] = []
    try:
        if "T" not in recurrence_id:
            candidates.append(datetime.strptime(recurrence_id, "%Y%m%d").date())
        else:
            moment = datetime.strptime(recurrence_id.rstrip("Z"), "%Y%m%dT%H%M%S")
            if not recurrence_id.endswith("Z"):
                candidates.append(moment.replace(tzinfo=time_zone))
            candidates.append(moment.replace(tzinfo=UTC))
    except ValueError:
        return None
    for candidate in candidates:
        for slot in exdates:
            # A date never equals a datetime, so series types cannot mix.
            if type(slot) is type(candidate) and slot == candidate:
                return slot
    return None


def _without_rule(event: _Event) -> _Event:
    """Return an occurrence as a single event."""
    event.rrule = None
    return event


def _expansion_time(value: date | datetime, time_zone: tzinfo) -> datetime:
    """Return the time at which a rule is expanded.

    Local time keeps a series at the same hour after a DST change.
    """
    if isinstance(value, datetime):
        return value.astimezone(time_zone)
    return datetime.combine(value, time())


def _sort_key(value: date | datetime) -> datetime:
    """Return a sortable time for dates and datetimes."""
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time(), dt_util.get_default_time_zone())


def _format_event(event: _Event, stamp: datetime, time_zone: str | None) -> list[str]:
    """Translate an event into RFC 5545 lines.

    Series and the occurrences that replace one of their times use the local
    time zone when there is one; the times of other events are in UTC.
    """
    zone = time_zone if event.rrule else None
    lines = [
        "BEGIN:VEVENT",
        f"UID:{_escape(event.uid)}",
        f"DTSTAMP:{_format_utc(stamp)}",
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
        return f"{name}:{_format_utc(value)}"
    local = dt_util.as_local(value).strftime("%Y%m%dT%H%M%S")
    return f"{name};TZID={time_zone}:{local}"


def _format_utc(value: datetime) -> str:
    """Format a datetime as an RFC 5545 UTC time."""
    return dt_util.as_utc(value).strftime("%Y%m%dT%H%M%SZ")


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
