"""Tests for the feed endpoint."""

from __future__ import annotations

import logging
from datetime import timedelta
from http import HTTPStatus

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.calendar import CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ical_feed.const import CONF_CALENDARS, CONF_PAST_DAYS
from custom_components.ical_feed.http import CACHE_TTL

from .conftest import FEED_URL, SECRET, WORK, MockCalendar, local

EXPECTED_FEED = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "PRODID:-//Home Assistant//iCal feed//EN\r\n"
    "CALSCALE:GREGORIAN\r\n"
    "X-WR-CALNAME:Family\\, Work\r\n"
    "X-WR-TIMEZONE:Europe/Amsterdam\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:meeting-1\r\n"
    "DTSTAMP:20261218T120000Z\r\n"
    "DTSTART:20261219T080000Z\r\n"
    "DTEND:20261219T090000Z\r\n"
    "SUMMARY:Planning\\, Q1\\; budget\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:a1b1a9964f11e1942bbeaf85a395b3cc33f2cf025923aa929d31ea125713e000\r\n"
    "DTSTAMP:20261218T120000Z\r\n"
    "DTSTART:20261220T170000Z\r\n"
    "DTEND:20261220T180000Z\r\n"
    "SUMMARY:Dinner with grandma and grandpa at the café near the lake\\, bring \r\n"
    " the photo album 📷\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:standup-20261221T083000\r\n"
    "DTSTAMP:20261218T120000Z\r\n"
    "DTSTART:20261221T073000Z\r\n"
    "DTEND:20261221T074500Z\r\n"
    "SUMMARY:Standup\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:standup-20261222T083000\r\n"
    "DTSTAMP:20261218T120000Z\r\n"
    "DTSTART:20261222T073000Z\r\n"
    "DTEND:20261222T074500Z\r\n"
    "SUMMARY:Standup\r\n"
    "STATUS:TENTATIVE\r\n"
    "END:VEVENT\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:christmas\r\n"
    "DTSTAMP:20261218T120000Z\r\n"
    "DTSTART;VALUE=DATE:20261224\r\n"
    "DTEND;VALUE=DATE:20261226\r\n"
    "SUMMARY:Christmas\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)


@pytest.mark.usefixtures("loaded_entry")
async def test_feed(
    hass: HomeAssistant, hass_client_no_auth: ClientSessionGenerator
) -> None:
    """The feed merges the calendars in the order of their events."""
    client = await hass_client_no_auth()

    response = await client.get(FEED_URL)

    assert response.status == HTTPStatus.OK
    assert response.headers["Content-Type"] == "text/calendar; charset=utf-8"
    assert response.headers["Last-Modified"] == "Fri, 18 Dec 2026 12:00:00 GMT"
    assert await response.text() == EXPECTED_FEED
    for line in EXPECTED_FEED.split("\r\n"):
        assert len(line.encode()) <= 75


async def test_feed_escapes_text(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """Descriptions keep their line breaks and backslashes."""
    hass.config_entries.async_update_entry(
        loaded_entry, options={**loaded_entry.options, CONF_CALENDARS: [WORK]}
    )
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    client = await hass_client_no_auth()

    text = await (await client.get(FEED_URL)).text()

    assert "DESCRIPTION:Agenda:\\nItem 1\\\\2\r\n" in text
    assert "LOCATION:Office\r\n" in text


async def test_feed_time_window(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """The feed asks the calendars for the configured number of days."""
    hass.config_entries.async_update_entry(
        loaded_entry, options={**loaded_entry.options, CONF_PAST_DAYS: 60}
    )
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    client = await hass_client_no_auth()

    text = await (await client.get(FEED_URL)).text()

    assert "SUMMARY:Too old\r\n" in text


@pytest.mark.parametrize(
    "url",
    [
        "/ical/wrong-secret/family.ics",
        "/ical/geheim-é/family.ics",
        f"/ical/{SECRET}/other.ics",
    ],
)
@pytest.mark.usefixtures("loaded_entry")
async def test_feed_not_found(
    hass_client_no_auth: ClientSessionGenerator, url: str
) -> None:
    """Only the secret and slug of a feed lead to it."""
    client = await hass_client_no_auth()

    response = await client.get(url)

    assert response.status == HTTPStatus.NOT_FOUND


async def test_feed_unloaded(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """A disabled feed is not served."""
    await hass.config_entries.async_unload(loaded_entry.entry_id)
    client = await hass_client_no_auth()

    response = await client.get(FEED_URL)

    assert response.status == HTTPStatus.NOT_FOUND


@pytest.mark.parametrize(
    "headers",
    [
        {"If-None-Match": "*"},
        {"If-Modified-Since": "Fri, 18 Dec 2026 12:00:00 GMT"},
        {"If-Modified-Since": "Fri, 18 Dec 2026 12:00:00"},
    ],
)
@pytest.mark.usefixtures("loaded_entry")
async def test_not_modified(
    hass_client_no_auth: ClientSessionGenerator, headers: dict[str, str]
) -> None:
    """A client with the current feed gets no body."""
    client = await hass_client_no_auth()

    response = await client.get(FEED_URL, headers=headers)

    assert response.status == HTTPStatus.NOT_MODIFIED
    assert await response.text() == ""


@pytest.mark.parametrize(
    "headers",
    [
        {"If-None-Match": '"other"'},
        # If-None-Match wins over a matching If-Modified-Since.
        {
            "If-None-Match": '"other"',
            "If-Modified-Since": "Fri, 18 Dec 2026 12:00:00 GMT",
        },
        {"If-Modified-Since": "Thu, 17 Dec 2026 12:00:00 GMT"},
        {"If-Modified-Since": "yesterday"},
    ],
)
@pytest.mark.usefixtures("loaded_entry")
async def test_modified(
    hass_client_no_auth: ClientSessionGenerator, headers: dict[str, str]
) -> None:
    """A client with an older or unknown feed gets the feed."""
    client = await hass_client_no_auth()

    response = await client.get(FEED_URL, headers=headers)

    assert response.status == HTTPStatus.OK


@pytest.mark.usefixtures("loaded_entry")
async def test_cache(
    hass_client_no_auth: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
    work: MockCalendar,
) -> None:
    """The feed is reused briefly; a changed feed gets a new date."""
    client = await hass_client_no_auth()
    first = await client.get(FEED_URL)
    etag = first.headers["ETag"]

    freezer.tick(timedelta(seconds=CACHE_TTL - 1))
    response = await client.get(FEED_URL, headers={"If-None-Match": etag})
    assert response.status == HTTPStatus.NOT_MODIFIED
    assert work.calls == 1

    # The DTSTAMP follows the clock, so the regenerated feed differs.
    freezer.tick(timedelta(seconds=2))
    response = await client.get(FEED_URL, headers={"If-None-Match": etag})
    assert work.calls == 2
    assert response.status == HTTPStatus.OK
    assert response.headers["ETag"] != etag
    assert response.headers["Last-Modified"] == "Fri, 18 Dec 2026 12:00:31 GMT"


@pytest.mark.usefixtures("loaded_entry")
async def test_cache_keeps_date_of_unchanged_feed(
    hass_client_no_auth: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A regenerated, identical feed keeps its Last-Modified date."""
    client = await hass_client_no_auth()
    first = await client.get(FEED_URL)

    # Only the moment the cache expires moves; the DTSTAMP stays the same.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            "custom_components.ical_feed.http.monotonic", lambda: 1e12, raising=True
        )
        second = await client.get(FEED_URL)

    assert second.headers["ETag"] == first.headers["ETag"]
    assert second.headers["Last-Modified"] == first.headers["Last-Modified"]


@pytest.mark.usefixtures("loaded_entry")
async def test_unavailable_calendar(
    hass_client_no_auth: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
    work: MockCalendar,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failing calendar leaves the others in the feed; logged once."""
    caplog.set_level(logging.INFO, logger="custom_components.ical_feed")
    client = await hass_client_no_auth()
    work.error = HomeAssistantError("Calendar server is down")

    for _ in range(2):
        text = await (await client.get(FEED_URL)).text()
        freezer.tick(timedelta(seconds=CACHE_TTL + 1))

    assert "SUMMARY:Christmas" not in text
    assert "SUMMARY:Dinner with grandma" in text
    assert caplog.text.count("Calendar calendar.work is unavailable") == 1

    work.error = None
    text = await (await client.get(FEED_URL)).text()

    assert "SUMMARY:Christmas" in text
    assert caplog.text.count("Calendar calendar.work is available again") == 1


async def test_event_without_uid_is_stable(
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
    family: MockCalendar,
) -> None:
    """An event without UID gets the same UID in every feed."""
    client = await hass_client_no_auth()
    first = await (await client.get(FEED_URL)).text()
    family.events.append(
        CalendarEvent(
            start=local(2026, 12, 18, 7, 0),
            end=local(2026, 12, 18, 8, 0),
            summary="Breakfast",
        )
    )
    loaded_entry.runtime_data.cache = None

    second = await (await client.get(FEED_URL)).text()

    uid = "UID:a1b1a9964f11e1942bbeaf85a395b3cc33f2cf025923aa929d31ea125713e000"
    assert uid in first
    assert uid in second
    assert "SUMMARY:Breakfast" in second
