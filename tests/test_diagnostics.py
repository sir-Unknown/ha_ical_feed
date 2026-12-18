"""Tests for the diagnostics."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ical_feed.const import CONF_CALENDARS

from .conftest import FEED_URL


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """Diagnostics hide the secret and show when the feed was requested."""
    feed_client = await hass_client_no_auth()
    await feed_client.get(FEED_URL, headers={"User-Agent": "Calendar/1.0"})
    hass.config.external_url = "https://example.com"
    hass.config_entries.async_update_entry(
        loaded_entry,
        options={**loaded_entry.options, CONF_CALENDARS: ["calendar.gone"]},
    )
    loaded_entry.runtime_data.unavailable.add("calendar.gone")

    diagnostics = await get_diagnostics_for_config_entry(
        hass, hass_client, loaded_entry
    )

    assert diagnostics == {
        "data": {"secret": "**REDACTED**"},
        "options": {
            "calendars": ["calendar.gone"],
            "slug": "family",
            "past_days": 7,
            "future_days": 30,
            "event_types": "all",
            "skip_tentative": False,
            "show_calendar_name": False,
            "private": False,
        },
        "feed_url": "https://example.com/ical/Ab3d…f6hI/family.ics",
        "calendars": {"calendar.gone": None},
        "unavailable_calendars": ["calendar.gone"],
        "last_request": "2026-12-18T12:00:00+00:00",
        "last_user_agent": "Calendar/1.0",
    }
