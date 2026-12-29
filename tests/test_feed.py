"""Tests for the contents of a feed."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

import pytest
from homeassistant.components.calendar import CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from ical.calendar_stream import IcsCalendarStream
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ical_feed.const import (
    CONF_CALENDARS,
    CONF_EVENT_TYPES,
    CONF_FUTURE_DAYS,
    CONF_PAST_DAYS,
    CONF_PRIVATE,
    CONF_SHOW_CALENDAR,
    CONF_SKIP_TENTATIVE,
)
from custom_components.ical_feed.feed import async_collect_feed

from .conftest import FAMILY, FEED_URL, NOW, WORK, MockCalendar, local

type Occurrence = tuple[datetime | date, str]


async def _feed(
    hass: HomeAssistant,
    client_factory: ClientSessionGenerator,
    entry: MockConfigEntry,
    **options: object,
) -> str:
    """Change the options of the feed and return the feed."""
    hass.config_entries.async_update_entry(entry, options={**entry.options, **options})
    await hass.config_entries.async_reload(entry.entry_id)
    client = await client_factory()
    feed: str = await (await client.get(FEED_URL)).text()
    return feed


def _parsed(feed: str) -> list[Occurrence]:
    """Expand the feed like a calendar app does."""
    calendar = IcsCalendarStream.calendar_from_ics(feed)
    timeline = calendar.timeline_tz(dt_util.get_default_time_zone())
    return sorted(
        ((event.start, event.summary or "") for event in timeline),
        key=lambda item: _instant(item[0]),
    )


async def _returned(
    hass: HomeAssistant, calendars: list[MockCalendar], days: tuple[int, int]
) -> list[Occurrence]:
    """Return what the calendars return for the window of the feed."""
    today = dt_util.start_of_local_day(NOW)
    start = today - timedelta(days=days[0])
    end = today + timedelta(days=days[1] + 1)
    events: dict[str, CalendarEvent] = {}
    for calendar in calendars:
        for event in await calendar.async_get_events(hass, start, end):
            key = f"{event.uid}-{event.recurrence_id}" if event.uid else str(id(event))
            events.setdefault(key, event)
    return sorted(
        ((event.start, event.summary) for event in events.values()),
        key=lambda item: _instant(item[0]),
    )


def _instant(value: datetime | date) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, datetime.min.time(), dt_util.UTC)


@pytest.mark.parametrize("days", [(7, 30), (60, 200)])
async def test_feed_holds_returned_events(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
    work: MockCalendar,
    family: MockCalendar,
    days: tuple[int, int],
) -> None:
    """A calendar app finds exactly the events the calendars returned.

    The second window crosses the start of daylight saving time, so the
    series has to keep its local hour.
    """
    feed = await _feed(
        hass,
        hass_client_no_auth,
        loaded_entry,
        **{CONF_PAST_DAYS: days[0], CONF_FUTURE_DAYS: days[1]},
    )

    assert _parsed(feed) == await _returned(hass, [family, work], days)
    assert feed.count("RRULE:") == 1


async def test_moved_occurrence_replaces_its_time(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """A moved occurrence stays part of its series in calendar apps."""
    client = await hass_client_no_auth()

    feed = await (await client.get(FEED_URL)).text()

    assert (
        "BEGIN:VEVENT\r\n"
        "UID:swim\r\n"
        "DTSTAMP:20261218T120000Z\r\n"
        "DTSTART:20270104T180000Z\r\n"
        "DTEND:20270104T184500Z\r\n"
        "RECURRENCE-ID;TZID=Europe/Amsterdam:20270104T180000\r\n"
    ) in feed
    # The replaced time is no exception of the series.
    assert "EXDATE;TZID=Europe/Amsterdam:20270104T180000" not in feed


@pytest.mark.parametrize(
    ("recurrence_id", "replaced"),
    [
        # Local time, as local calendars report it.
        ("20261221T070000", True),
        # UTC time, with and without the Z.
        ("20261221T060000Z", True),
        ("20261221T060000", True),
        # A recurrence ID that matches no time of the series.
        ("20261225T070000", False),
        ("tomorrow", False),
    ],
)
async def test_recurrence_id_formats(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
    work: MockCalendar,
    recurrence_id: str,
    replaced: bool,
) -> None:
    """Moved occurrences are matched to their time in any common format."""
    work.events = [
        CalendarEvent(
            start=local(2026, 12, day, 7, 0),
            end=local(2026, 12, day, 8, 0),
            summary="Run",
            uid="run",
            recurrence_id=f"202612{day:02}T070000",
            rrule="FREQ=DAILY",
        )
        for day in (19, 20, 22)
    ] + [
        CalendarEvent(
            start=local(2026, 12, 21, 9, 0),
            end=local(2026, 12, 21, 10, 0),
            summary="Run",
            uid="run",
            recurrence_id=recurrence_id,
            rrule="FREQ=DAILY",
        )
    ]

    feed = await _feed(
        hass, hass_client_no_auth, loaded_entry, **{CONF_CALENDARS: [WORK]}
    )

    assert ("RECURRENCE-ID" in feed) is replaced
    assert _parsed(feed) == await _returned(hass, [work], (7, 30))


@pytest.mark.parametrize(
    ("event_types", "skip_tentative", "present", "absent"),
    [
        ("all", False, {"Christmas", "Standup", "Swimming"}, set()),
        ("timed", False, {"Standup", "Swimming"}, {"Christmas"}),
        ("all_day", False, {"Christmas"}, {"Standup", "Swimming", "Planning"}),
        ("all", True, {"Christmas", "Standup"}, set()),
    ],
)
async def test_filters(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
    event_types: str,
    skip_tentative: bool,
    present: set[str],
    absent: set[str],
) -> None:
    """The feed only includes the kinds of events chosen in the options."""
    feed = await _feed(
        hass,
        hass_client_no_auth,
        loaded_entry,
        **{CONF_EVENT_TYPES: event_types, CONF_SKIP_TENTATIVE: skip_tentative},
    )

    occurrences = _parsed(feed)
    summaries = {summary.split(",")[0] for _, summary in occurrences}
    assert present <= summaries
    assert not absent & summaries
    tentative = local(2026, 12, 22, 8, 30)
    assert (tentative in {start for start, _ in occurrences}) is (
        event_types != "all_day" and not skip_tentative
    )


async def test_colors(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    entity_registry: er.EntityRegistry,
    loaded_entry: MockConfigEntry,
) -> None:
    """The colors of the calendars in Home Assistant reach calendar apps."""
    entity_registry.async_update_entity_options(WORK, "calendar", {"color": "#e53935"})

    feed = await _feed(hass, hass_client_no_auth, loaded_entry)

    # The feed takes the color of its first calendar with one.
    assert "COLOR:crimson\r\nX-APPLE-CALENDAR-COLOR:#E53935\r\n" in feed
    # In a feed of several calendars, events show their calendar's color.
    christmas = feed[feed.index("UID:christmas") :]
    assert "COLOR:crimson\r\n" in christmas[: christmas.index("END:VEVENT")]
    swimming = feed[feed.index("UID:swim") :]
    assert "COLOR:" not in swimming[: swimming.index("END:VEVENT")]

    feed = await _feed(
        hass, hass_client_no_auth, loaded_entry, **{CONF_CALENDARS: [WORK]}
    )

    assert feed.count("COLOR:crimson") == 1


async def test_series_time_zone(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """The time zone of a series lists the start of daylight saving time."""
    feed = await _feed(
        hass, hass_client_no_auth, loaded_entry, **{CONF_FUTURE_DAYS: 200}
    )

    assert (
        "BEGIN:DAYLIGHT\r\n"
        "DTSTART:20270328T020000\r\n"
        "TZOFFSETFROM:+0100\r\n"
        "TZOFFSETTO:+0200\r\n"
        "TZNAME:CEST\r\n"
        "END:DAYLIGHT\r\n"
    ) in feed
    # The last occurrence, at 18:00 in summer time.
    assert "RRULE:FREQ=WEEKLY;BYDAY=MO;UNTIL=20270628T160000Z\r\n" in feed


async def test_series_in_utc(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """Without a local time zone, series are in UTC too."""
    await hass.config.async_set_time_zone("UTC")
    client = await hass_client_no_auth()

    feed = await (await client.get(FEED_URL)).text()

    assert "VTIMEZONE" not in feed
    assert "DTSTART:20261214T170000Z\r\n" in feed
    assert "EXDATE:20261228T170000Z\r\n" in feed


@pytest.mark.parametrize(
    ("events", "series"),
    [
        pytest.param(
            [
                CalendarEvent(
                    start=date(2026, 12, day),
                    end=date(2026, 12, day + 1),
                    summary="Bins",
                    uid="bins",
                    recurrence_id=f"202612{day:02}",
                    rrule="FREQ=DAILY;INTERVAL=2",
                )
                for day in (19, 21, 25)
            ],
            True,
            id="all-day",
        ),
        pytest.param(
            [
                CalendarEvent(
                    # Moved from Monday to Tuesday: cannot start the series.
                    start=local(2026, 12, 22, 7, 0),
                    end=local(2026, 12, 22, 8, 0),
                    summary="Run",
                    uid="run",
                    recurrence_id="20261221T070000",
                    rrule="FREQ=WEEKLY;BYDAY=MO",
                ),
                CalendarEvent(
                    start=local(2026, 12, 28, 7, 0),
                    end=local(2026, 12, 28, 8, 0),
                    summary="Run",
                    uid="run",
                    recurrence_id="20261228T070000",
                    rrule="FREQ=WEEKLY;BYDAY=MO",
                ),
                CalendarEvent(
                    start=local(2027, 1, 4, 7, 0),
                    end=local(2027, 1, 4, 8, 0),
                    summary="Run",
                    uid="run",
                    recurrence_id="20270104T070000",
                    rrule="FREQ=WEEKLY;BYDAY=MO",
                ),
            ],
            True,
            id="moved-first",
        ),
        pytest.param(
            [
                CalendarEvent(
                    start=local(2026, 12, 19, 7, 0),
                    end=local(2026, 12, 19, 8, 0),
                    summary="Talk",
                    uid="talk",
                    recurrence_id="20261219T070000",
                    rrule="FREQ=DAILY",
                )
            ],
            False,
            id="one-occurrence",
        ),
        pytest.param(
            [
                CalendarEvent(
                    start=local(2026, 12, day, 7, 0),
                    end=local(2026, 12, day, 8, 0),
                    summary=f"Lesson {day}",
                    uid="lesson",
                    recurrence_id=f"202612{day:02}T070000",
                    rrule="FREQ=DAILY",
                )
                for day in (19, 20, 21)
            ],
            False,
            id="changed-occurrences",
        ),
    ],
)
async def test_series(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
    work: MockCalendar,
    events: list[CalendarEvent],
    series: bool,
) -> None:
    """Occurrences become a series only when that keeps them unchanged."""
    work.events = events

    feed = await _feed(
        hass, hass_client_no_auth, loaded_entry, **{CONF_CALENDARS: [WORK]}
    )

    assert ("RRULE:" in feed) is series
    assert _parsed(feed) == await _returned(hass, [work], (7, 30))


async def test_private(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
    family: MockCalendar,
) -> None:
    """A private feed only shows when the calendars are busy."""
    feed = await _feed(
        hass,
        hass_client_no_auth,
        loaded_entry,
        **{CONF_PRIVATE: True, CONF_SHOW_CALENDAR: True},
    )

    for text in ("Planning", "Swimming", "Pool", "Office", "Agenda", "Dinner"):
        assert text not in feed
    summaries = {summary for _, summary in _parsed(feed)}
    assert summaries == {"Family", "Work"}
    # Hiding the details keeps the series together.
    assert feed.count("RRULE:") == 1


async def test_show_calendar_name(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """Titles can start with the name of their calendar."""
    feed = await _feed(
        hass, hass_client_no_auth, loaded_entry, **{CONF_SHOW_CALENDAR: True}
    )

    summaries = {summary for _, summary in _parsed(feed)}
    assert "[Work] Christmas" in summaries
    assert "[Family] Swimming" in summaries
    # Calendars that share an event: the first calendar names it.
    assert "[Family] Planning, Q1; budget" in summaries


async def test_control_characters(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
    work: MockCalendar,
) -> None:
    """Invisible characters in pasted text do not make the feed unreadable."""
    start = local(2026, 12, 21, 7, 0)
    work.events = [
        CalendarEvent(
            start=start,
            end=local(2026, 12, 21, 8, 0),
            summary="Din\x00ner\x7f",
            # Word processors use a vertical tab for a line break.
            description="Bring:\x0bwine\tand\x1b bread",
            uid="dinner",
        )
    ]

    feed = await _feed(
        hass, hass_client_no_auth, loaded_entry, **{CONF_CALENDARS: [WORK]}
    )

    assert _parsed(feed) == [(start, "Dinner")]
    assert "DESCRIPTION:Bring:\\nwine\tand bread\r\n" in feed


async def test_cancelled_calendar(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, work: MockCalendar
) -> None:
    """A cancelled calendar stops the feed, and does not count as unavailable."""
    work.error = asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await async_collect_feed(hass, loaded_entry)

    assert not loaded_entry.runtime_data.unavailable


async def test_calendar_without_state(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """A calendar that is gone does not break the feed."""
    feed = await _feed(
        hass,
        hass_client_no_auth,
        loaded_entry,
        **{CONF_CALENDARS: [FAMILY, "calendar.gone"], CONF_SHOW_CALENDAR: True},
    )

    assert "SUMMARY:[Family] Swimming\r\n" in feed
