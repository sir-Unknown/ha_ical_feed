"""Collect the events of the calendars of a feed."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEvent, CalendarEventStatus
from homeassistant.components.calendar.const import (
    DATA_COMPONENT as CALENDAR_DATA_COMPONENT,
)
from homeassistant.components.calendar.const import DOMAIN as CALENDAR_DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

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
from .ical_writer import Event, FeedDocument, combine_series, sort_key
from .models import ICalFeedConfigEntry

_LOGGER = logging.getLogger(__name__)

PRODUCT_ID = "-//Home Assistant//iCal feed//EN"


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
    events: list[Event] = []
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

    time_zone = dt_util.get_default_time_zone()
    events = combine_series(events, time_zone)
    events.sort(key=lambda event: sort_key(event.start, time_zone))

    # Calendars can share an event; a feed may hold each one only once.
    seen: set[tuple[str, date | datetime | None]] = set()
    unique: list[Event] = []
    for event in events:
        if (key := (event.uid, event.replaces)) not in seen:
            seen.add(key)
            unique.append(event)

    _LOGGER.debug("Feed %s has %s events", entry.title, len(unique))
    return FeedDocument(
        product_id=PRODUCT_ID,
        title=entry.title,
        time_zone=time_zone,
        time_zone_name=hass.config.time_zone,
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


def _feed_event(
    entity_id: str,
    calendar_name: str,
    event: CalendarEvent,
    color: str | None,
    *,
    private: bool,
    show_calendar: bool,
) -> Event:
    """Apply the feed options to a calendar event."""
    if private:
        # Only show that the calendar is busy.
        summary, description, location = calendar_name, None, None
    else:
        summary = event.summary
        if show_calendar:
            summary = f"[{calendar_name}] {summary}"
        description, location = event.description, event.location
    return Event(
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
