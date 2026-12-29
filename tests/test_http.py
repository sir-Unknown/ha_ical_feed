"""Tests for the feed endpoint."""

from __future__ import annotations

import hashlib
import logging
from datetime import timedelta
from http import HTTPStatus
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.calendar import CalendarEvent
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ical_feed.const import CONF_CALENDARS, CONF_PAST_DAYS
from custom_components.ical_feed.http import CACHE_TTL
from custom_components.ical_feed.store import RetiredSecrets

from .conftest import FEED_URL, SECRET, WORK, MockCalendar, local

EXPECTED_FEED = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "PRODID:-//Home Assistant//iCal feed//EN\r\n"
    "CALSCALE:GREGORIAN\r\n"
    "X-WR-CALNAME:Family\\, Work\r\n"
    "X-WR-TIMEZONE:Europe/Amsterdam\r\n"
    "REFRESH-INTERVAL;VALUE=DURATION:PT15M\r\n"
    "X-PUBLISHED-TTL:PT15M\r\n"
    "BEGIN:VTIMEZONE\r\n"
    "TZID:Europe/Amsterdam\r\n"
    "BEGIN:STANDARD\r\n"
    "DTSTART:20261210T000000\r\n"
    "TZOFFSETFROM:+0100\r\n"
    "TZOFFSETTO:+0100\r\n"
    "TZNAME:CET\r\n"
    "END:STANDARD\r\n"
    "END:VTIMEZONE\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:swim\r\n"
    "DTSTAMP:20261218T120000Z\r\n"
    "DTSTART;TZID=Europe/Amsterdam:20261214T180000\r\n"
    "DTEND;TZID=Europe/Amsterdam:20261214T184500\r\n"
    "RRULE:FREQ=WEEKLY;BYDAY=MO;UNTIL=20270111T170000Z\r\n"
    "EXDATE;TZID=Europe/Amsterdam:20261228T180000\r\n"
    "SUMMARY:Swimming\r\n"
    "LOCATION:Pool\r\n"
    "END:VEVENT\r\n"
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
    "BEGIN:VEVENT\r\n"
    "UID:swim\r\n"
    "DTSTAMP:20261218T120000Z\r\n"
    "DTSTART:20270104T180000Z\r\n"
    "DTEND:20270104T184500Z\r\n"
    "RECURRENCE-ID;TZID=Europe/Amsterdam:20270104T180000\r\n"
    "SUMMARY:Swimming\r\n"
    "LOCATION:Pool\r\n"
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
        "/api/ical_feed/wrong-secret/feeds.ics",
        "/api/ical_feed/geheim-é/feeds.ics",
        f"/api/ical_feed/{SECRET}/other.ics",
    ],
)
@pytest.mark.usefixtures("loaded_entry")
async def test_feed_not_found(
    hass_client_no_auth: ClientSessionGenerator,
    caplog: pytest.LogCaptureFixture,
    url: str,
) -> None:
    """Only the secret of a feed and its file name lead to it.

    A wrong secret is reported like a failed login, which counts toward the
    IP ban of Home Assistant.
    """
    client = await hass_client_no_auth()

    response = await client.get(url)

    assert response.status == HTTPStatus.NOT_FOUND
    wrong_secret = SECRET not in url
    assert ("invalid authentication" in caplog.text) is wrong_secret


async def test_replaced_link_is_gone(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    hass_storage: dict[str, Any],
    loaded_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Old links answer 410, so calendar apps can stop polling them."""
    result = await loaded_entry.start_reconfigure_flow(hass)
    await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    client = await hass_client_no_auth()

    response = await client.get(FEED_URL)

    assert response.status == HTTPStatus.GONE
    assert "invalid authentication" not in caplog.text

    # The old link stays known after a restart, without storing the secret.
    freezer.tick(timedelta(seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    stored = hass_storage["ical_feed.retired_secrets"]["data"]["secrets"]
    assert stored == [hashlib.sha256(SECRET.encode()).hexdigest()]
    retired = RetiredSecrets(hass)
    await retired.async_load()
    assert SECRET in retired


async def test_deleted_feed_is_gone(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """The link of a deleted feed answers 410."""
    await hass.config_entries.async_remove(loaded_entry.entry_id)
    client = await hass_client_no_auth()

    response = await client.get(FEED_URL)

    assert response.status == HTTPStatus.GONE


@pytest.mark.usefixtures("loaded_entry")
async def test_head(hass_client_no_auth: ClientSessionGenerator) -> None:
    """Calendar apps can check the feed without downloading it."""
    client = await hass_client_no_auth()

    response = await client.head(FEED_URL)

    assert response.status == HTTPStatus.OK
    assert response.headers["Content-Type"] == "text/calendar; charset=utf-8"
    assert await response.read() == b""


@pytest.mark.usefixtures("loaded_entry")
async def test_compressed(hass_client_no_auth: ClientSessionGenerator) -> None:
    """Clients that accept gzip get a compressed feed."""
    client = await hass_client_no_auth()

    response = await client.get(FEED_URL, headers={"Accept-Encoding": "gzip"})

    assert response.headers["Content-Encoding"] == "gzip"
    assert await response.text() == EXPECTED_FEED


@pytest.mark.parametrize("disable", [False, True])
async def test_feed_unloaded(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
    disable: bool,
) -> None:
    """A feed that is not loaded answers 503, without counting a wrong login."""
    if disable:
        await hass.config_entries.async_set_disabled_by(
            loaded_entry.entry_id, ConfigEntryDisabler.USER
        )
    else:
        await hass.config_entries.async_unload(loaded_entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_client_no_auth()

    response = await client.get(FEED_URL)

    assert response.status == HTTPStatus.SERVICE_UNAVAILABLE
    assert "invalid authentication" not in caplog.text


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

    work.events.append(
        CalendarEvent(
            start=local(2026, 12, 23, 9, 0),
            end=local(2026, 12, 23, 10, 0),
            summary="Review",
            uid="review",
        )
    )
    freezer.tick(timedelta(seconds=2))
    response = await client.get(FEED_URL, headers={"If-None-Match": etag})
    assert work.calls == 2
    assert response.status == HTTPStatus.OK
    assert response.headers["ETag"] != etag
    assert response.headers["Last-Modified"] == "Fri, 18 Dec 2026 12:00:31 GMT"
    assert "DTSTAMP:20261218T120031Z\r\n" in await response.text()


@pytest.mark.usefixtures("loaded_entry")
async def test_unchanged_feed_keeps_date(
    hass_client_no_auth: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
    work: MockCalendar,
) -> None:
    """A feed with the same events stays the same all day.

    So calendar apps that check it get `304 Not Modified`.
    """
    client = await hass_client_no_auth()
    first = await client.get(FEED_URL)
    etag = first.headers["ETag"]

    # 23:00 in Amsterdam, far beyond the cache.
    freezer.tick(timedelta(hours=10))
    response = await client.get(FEED_URL, headers={"If-None-Match": etag})

    assert work.calls == 2
    assert response.status == HTTPStatus.NOT_MODIFIED
    assert response.headers["Last-Modified"] == first.headers["Last-Modified"]

    # The next day, the time window moves.
    freezer.tick(timedelta(hours=1))
    response = await client.get(FEED_URL, headers={"If-None-Match": etag})

    assert response.status == HTTPStatus.OK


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
