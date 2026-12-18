"""Tests for the sensor that shows when a feed was last requested."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNKNOWN, EntityCategory
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ical_feed.const import DOMAIN

from .conftest import FEED_URL

SENSOR = "sensor.family_work_last_request"


async def test_last_request(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
    device_registry: dr.DeviceRegistry,
    entity_registry: er.EntityRegistry,
    loaded_entry: MockConfigEntry,
) -> None:
    """Every request of a calendar app updates the sensor."""
    assert hass.states.get(SENSOR).state == STATE_UNKNOWN  # type: ignore[union-attr]
    client = await hass_client_no_auth()

    await client.get(FEED_URL)
    freezer.tick(timedelta(minutes=15))
    # Served from the cache or not, a request is a request.
    await client.get(FEED_URL)
    await client.get(FEED_URL)

    state = hass.states.get(SENSOR)
    assert state is not None
    assert state.state == "2026-12-18T12:15:00+00:00"
    assert state.attributes["device_class"] == "timestamp"
    entity = entity_registry.async_get(SENSOR)
    assert entity is not None
    assert entity.entity_category is EntityCategory.DIAGNOSTIC
    device = device_registry.async_get(entity.device_id or "")
    assert isinstance(device, dr.DeviceEntry)
    assert device.identifiers == {(DOMAIN, loaded_entry.entry_id)}
    assert device.entry_type is dr.DeviceEntryType.SERVICE


@pytest.mark.usefixtures("calendars")
async def test_restored_after_restart(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """After a restart, the sensor still knows the last request."""
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(SENSOR, "2026-12-17T08:00:00+00:00"),
                {
                    "native_value": {
                        "__type": "<class 'datetime.datetime'>",
                        "isoformat": "2026-12-17T08:00:00+00:00",
                    },
                    "native_unit_of_measurement": None,
                },
            )
        ],
    )
    config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(SENSOR)
    assert state is not None
    assert state.state == "2026-12-17T08:00:00+00:00"
