"""HTTP endpoint that serves the calendars as an iCal feed."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
from datetime import date, datetime, timedelta
from email.utils import format_datetime, parsedate_to_datetime
from time import monotonic

from aiohttp import web
from homeassistant.components.calendar import CalendarEvent
from homeassistant.components.calendar.const import (
    DATA_COMPONENT as CALENDAR_DATA_COMPONENT,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.http import HomeAssistantView
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CALENDARS,
    CONF_FUTURE_DAYS,
    CONF_PAST_DAYS,
    CONF_SECRET,
    CONF_SLUG,
    DOMAIN,
    FEED_PATH,
    ICAL_EXTENSION,
)
from .models import FeedCache, ICalFeedConfigEntry

_LOGGER = logging.getLogger(__name__)

ICAL_CONTENT_TYPE = "text/calendar"
# Calendar apps poll; a short cache keeps bursts of requests cheap.
CACHE_TTL = 30.0
# RFC 5545 section 3.1: lines longer than 75 octets must be folded.
_MAX_LINE_OCTETS = 75


class ICalFeedView(HomeAssistantView):
    """Serve the feeds; the secret in the path replaces authentication."""

    name = "api:ical_feed"
    requires_auth = False
    url = FEED_PATH + "/{secret}/{feed}" + ICAL_EXTENSION

    def __init__(self, hass: HomeAssistant) -> None:
        """Store the Home Assistant instance."""
        self.hass = hass

    async def get(self, request: web.Request, secret: str, feed: str) -> web.Response:
        """Return the iCal feed that belongs to the secret."""
        entry = _find_entry(self.hass, secret)
        if entry is None or feed != entry.options[CONF_SLUG]:
            raise web.HTTPNotFound

        data = entry.runtime_data
        if (cache := data.cache) is None or cache.expires_at <= monotonic():
            payload = await async_generate_feed(self.hass, entry)
            etag = f'"{hashlib.sha256(payload.encode()).hexdigest()}"'
            # An unchanged feed keeps its date, so clients can revalidate.
            last_modified = (
                cache.last_modified
                if cache is not None and cache.etag == etag
                else dt_util.utcnow().replace(microsecond=0)
            )
            cache = data.cache = FeedCache(
                payload, etag, last_modified, monotonic() + CACHE_TTL
            )

        headers = {
            "ETag": cache.etag,
            "Last-Modified": format_datetime(cache.last_modified, usegmt=True),
            "Cache-Control": "private, max-age=0, must-revalidate",
        }
        if _is_not_modified(request, cache):
            return web.Response(status=web.HTTPNotModified.status_code, headers=headers)
        return web.Response(
            text=cache.payload,
            content_type=ICAL_CONTENT_TYPE,
            charset="utf-8",
            headers=headers,
        )


def _find_entry(hass: HomeAssistant, secret: str) -> ICalFeedConfigEntry | None:
    """Return the loaded feed that uses the secret."""
    secret_bytes = secret.encode()
    entry: ICalFeedConfigEntry
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        # Bytes, since `compare_digest` rejects non-ASCII strings.
        if secrets.compare_digest(entry.data[CONF_SECRET].encode(), secret_bytes):
            return entry
    return None


def _is_not_modified(request: web.Request, cache: FeedCache) -> bool:
    """Return whether the client already has the current feed."""
    if if_none_match := request.headers.get("If-None-Match"):
        # If-None-Match takes precedence over If-Modified-Since (RFC 9110).
        tags = {tag.strip() for tag in if_none_match.split(",")}
        return "*" in tags or cache.etag in tags

    if if_modified_since := request.headers.get("If-Modified-Since"):
        try:
            since = parsedate_to_datetime(if_modified_since)
        except TypeError, ValueError:
            return False
        if since.tzinfo is None:
            since = since.replace(tzinfo=dt_util.UTC)
        return cache.last_modified <= since

    return False


async def async_generate_feed(hass: HomeAssistant, entry: ICalFeedConfigEntry) -> str:
    """Collect the events of the calendars of a feed as an iCal document."""
    options = entry.options
    now = dt_util.utcnow()
    start = dt_util.as_local(now - timedelta(days=options[CONF_PAST_DAYS]))
    end = dt_util.as_local(now + timedelta(days=options[CONF_FUTURE_DAYS]))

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

    unavailable = entry.runtime_data.unavailable
    events: list[tuple[str, CalendarEvent]] = []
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
        events.extend((entity_id, event) for event in result)

    events.sort(key=lambda item: item[1].start_datetime_local)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Home Assistant//iCal feed//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape(entry.title)}",
        # Times are in UTC; this only tells apps where the calendar lives.
        f"X-WR-TIMEZONE:{hass.config.time_zone}",
    ]
    seen: set[str] = set()
    for entity_id, event in events:
        uid = _event_uid(entity_id, event)
        # Calendars can share an event; a feed may hold each UID only once.
        if uid in seen:
            continue
        seen.add(uid)
        lines.extend(_format_event(uid, event, now))
    lines.append("END:VCALENDAR")

    _LOGGER.debug("Feed %s has %s events", entry.title, len(seen))
    return "".join(f"{_fold(line)}\r\n" for line in lines)


def _event_uid(entity_id: str, event: CalendarEvent) -> str:
    """Return a UID that is unique for every event in the feed."""
    if event.uid:
        # Each occurrence of a recurring event shares the UID of the series.
        if event.recurrence_id:
            return f"{event.uid}-{event.recurrence_id}"
        return event.uid
    source = f"{entity_id}-{event.start.isoformat()}-{event.summary}"
    return hashlib.sha256(source.encode()).hexdigest()


def _format_event(uid: str, event: CalendarEvent, now: datetime) -> list[str]:
    """Translate a calendar event into RFC 5545 lines."""
    lines = [
        "BEGIN:VEVENT",
        f"UID:{_escape(uid)}",
        f"DTSTAMP:{_format_utc(now)}",
        _format_time("DTSTART", event.start),
        _format_time("DTEND", event.end),
        f"SUMMARY:{_escape(event.summary)}",
    ]
    if event.description:
        lines.append(f"DESCRIPTION:{_escape(event.description)}")
    if event.location:
        lines.append(f"LOCATION:{_escape(event.location)}")
    if event.status:
        lines.append(f"STATUS:{event.status.value.upper()}")
    lines.append("END:VEVENT")
    return lines


def _format_time(name: str, value: date | datetime) -> str:
    """Format the start or end of an event.

    UTC needs no VTIMEZONE definition, which every app understands.
    """
    if not isinstance(value, datetime):
        return f"{name};VALUE=DATE:{value.strftime('%Y%m%d')}"
    return f"{name}:{_format_utc(value)}"


def _format_utc(value: datetime) -> str:
    """Format a datetime as an RFC 5545 UTC time."""
    return dt_util.as_utc(value).strftime("%Y%m%dT%H%M%SZ")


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
