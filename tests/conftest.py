"""Fixtures for the iCal feed tests."""

from __future__ import annotations

import logging
from collections.abc import Generator
from datetime import date, datetime, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEvent,
    CalendarEventStatus,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, MockPlatform, mock_platform

from custom_components.ical_feed import log_filter
from custom_components.ical_feed.const import (
    CONF_CALENDARS,
    CONF_EVENT_TYPES,
    CONF_FUTURE_DAYS,
    CONF_PAST_DAYS,
    CONF_PRIVATE,
    CONF_SECRET,
    CONF_SHOW_CALENDAR,
    CONF_SKIP_TENTATIVE,
    DOMAIN,
)

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=dt_util.UTC)
SECRET = "Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z-_Ab3dEf6hI"
FEED_URL = f"/api/ical_feed/{SECRET}/feeds.ics"
WORK = "calendar.work"
FAMILY = "calendar.family"


def local(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    """Return a datetime in the time zone of Home Assistant."""
    return datetime(
        year, month, day, hour, minute, tzinfo=dt_util.get_default_time_zone()
    )


class MockCalendar(CalendarEntity):
    """A calendar with a fixed list of events."""

    def __init__(
        self, name: str, unique_id: str | None, events: list[CalendarEvent]
    ) -> None:
        """Set the name and events of the calendar."""
        self._attr_name = name
        self._attr_unique_id = unique_id
        self.events = events
        self.error: BaseException | None = None
        self.calls = 0

    @property
    def event(self) -> CalendarEvent | None:
        """Return no current event."""
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return the events between the dates."""
        self.calls += 1
        if self.error is not None:
            raise self.error
        return [
            event
            for event in self.events
            if event.start_datetime_local < end_date
            and event.end_datetime_local > start_date
        ]


@pytest.fixture(autouse=True)
async def frozen_time(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Run every test at the same moment in the Amsterdam time zone."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(NOW)
    # The access log cannot read the UTC offset of the frozen clock.
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


@pytest.fixture(autouse=True)
def fresh_log_filter(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Start every test without secrets to redact from the logs."""
    secret_filter = log_filter.SecretRedactingFilter()
    monkeypatch.setattr(log_filter, "_FILTER", secret_filter)
    yield
    # Some handlers of pytest outlive the test.
    for handler in logging.getLogger().handlers:
        handler.removeFilter(secret_filter)


@pytest.fixture
def work() -> MockCalendar:
    """Return a calendar that is in the entity registry."""
    return MockCalendar(
        "Work",
        "work",
        [
            CalendarEvent(
                start=local(2026, 12, 19, 9, 0),
                end=local(2026, 12, 19, 10, 0),
                summary="Planning, Q1; budget",
                description="Agenda:\nItem 1\\2",
                location="Office",
                uid="meeting-1",
            ),
            CalendarEvent(
                start=date(2026, 12, 24),
                end=date(2026, 12, 26),
                summary="Christmas",
                uid="christmas",
            ),
            CalendarEvent(
                start=local(2026, 12, 21, 8, 30),
                end=local(2026, 12, 21, 8, 45),
                summary="Standup",
                uid="standup",
                recurrence_id="20261221T083000",
            ),
            CalendarEvent(
                start=local(2026, 12, 22, 8, 30),
                end=local(2026, 12, 22, 8, 45),
                summary="Standup",
                uid="standup",
                recurrence_id="20261222T083000",
                status=CalendarEventStatus.TENTATIVE,
            ),
            CalendarEvent(
                start=local(2026, 11, 1, 9, 0),
                end=local(2026, 11, 1, 10, 0),
                summary="Too old",
            ),
        ],
    )


def swimming() -> list[CalendarEvent]:
    """Return a weekly series, as calendars return it: one event per week.

    One week is cancelled and one moved to a later hour; the series crosses
    the start of daylight saving time on 28 March 2027.
    """
    events = []
    day = date(2026, 11, 2)
    while day < date(2027, 7, 1):
        if day != date(2026, 12, 28):
            hour = 19 if day == date(2027, 1, 4) else 18
            events.append(
                CalendarEvent(
                    start=local(day.year, day.month, day.day, hour, 0),
                    end=local(day.year, day.month, day.day, hour, 45),
                    summary="Swimming",
                    location="Pool",
                    uid="swim",
                    recurrence_id=f"{day:%Y%m%d}T180000",
                    rrule="FREQ=WEEKLY;BYDAY=MO;COUNT=100",
                )
            )
        day += timedelta(weeks=1)
    return events


@pytest.fixture
def family() -> MockCalendar:
    """Return a calendar without unique ID, so only with a state."""
    return MockCalendar(
        "Family",
        None,
        [
            CalendarEvent(
                start=local(2026, 12, 20, 18, 0),
                end=local(2026, 12, 20, 19, 0),
                summary="Dinner with grandma and grandpa at the café near the "
                "lake, bring the photo album 📷",
            ),
            # The same invitation as in the work calendar.
            CalendarEvent(
                start=local(2026, 12, 19, 9, 0),
                end=local(2026, 12, 19, 10, 0),
                summary="Planning, Q1; budget",
                uid="meeting-1",
            ),
            *swimming(),
        ],
    )


@pytest.fixture
async def calendars(
    hass: HomeAssistant, work: MockCalendar, family: MockCalendar
) -> None:
    """Set up the work and family calendars."""

    async def _async_setup_platform(
        hass: HomeAssistant,
        config: ConfigType,
        async_add_entities: AddEntitiesCallback,
        discovery_info: DiscoveryInfoType | None = None,
    ) -> None:
        async_add_entities([work, family])

    mock_platform(
        hass, "test.calendar", MockPlatform(async_setup_platform=_async_setup_platform)
    )
    assert await async_setup_component(
        hass, "calendar", {"calendar": {"platform": "test"}}
    )
    await hass.async_block_till_done()


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a feed of both calendars."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Family, Work",
        data={CONF_SECRET: SECRET},
        options={
            CONF_CALENDARS: [FAMILY, WORK],
            CONF_PAST_DAYS: 7,
            CONF_FUTURE_DAYS: 30,
            CONF_EVENT_TYPES: "all",
            CONF_SKIP_TENTATIVE: False,
            CONF_SHOW_CALENDAR: False,
            CONF_PRIVATE: False,
        },
        version=1,
        minor_version=6,
    )


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant, calendars: None, config_entry: MockConfigEntry
) -> MockConfigEntry:
    """Set up the feed."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
