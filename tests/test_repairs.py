"""Tests for the repair of feeds with missing calendars."""

from __future__ import annotations

import pytest
from homeassistant.components.repairs import DOMAIN as REPAIRS_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.repairs import (
    process_repair_fix_flow,
    start_repair_fix_flow,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ical_feed.const import CONF_CALENDARS, DOMAIN
from custom_components.ical_feed.repairs import (
    MissingCalendarFixFlow,
    async_create_fix_flow,
)

from .conftest import FAMILY, WORK


@pytest.fixture
async def broken_entry(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> MockConfigEntry:
    """Return a feed of which one calendar is gone."""
    assert await async_setup_component(hass, REPAIRS_DOMAIN, {})
    hass.config_entries.async_update_entry(
        loaded_entry,
        options={**loaded_entry.options, CONF_CALENDARS: [WORK, "calendar.gone"]},
    )
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    return loaded_entry


async def test_fix_missing_calendar(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    broken_entry: MockConfigEntry,
) -> None:
    """Choosing new calendars fixes the feed."""
    client = await hass_client()
    issue_id = f"{broken_entry.entry_id}_missing_calendar"

    flow = await start_repair_fix_flow(client, DOMAIN, issue_id)
    assert flow["type"] == "form"
    assert flow["description_placeholders"] == {
        "entry": "Family, Work",
        "calendars": "calendar.gone",
    }
    suggested = flow["data_schema"][0]["description"]["suggested_value"]
    assert suggested == [WORK]

    flow = await process_repair_fix_flow(client, flow["flow_id"], {CONF_CALENDARS: []})
    assert flow["type"] == "form"
    assert flow["errors"] == {CONF_CALENDARS: "no_selection"}

    flow = await process_repair_fix_flow(
        client, flow["flow_id"], {CONF_CALENDARS: [WORK, FAMILY]}
    )
    await hass.async_block_till_done()

    assert flow["type"] == "create_entry"
    assert broken_entry.options[CONF_CALENDARS] == [FAMILY, WORK]
    assert broken_entry.state is ConfigEntryState.LOADED
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_fix_removed_feed(hass: HomeAssistant) -> None:
    """A repair of a feed that was deleted meanwhile aborts."""
    flow = await async_create_fix_flow(
        hass, "removed_missing_calendar", {"entry_id": "removed"}
    )
    assert isinstance(flow, MissingCalendarFixFlow)
    flow.hass = hass

    result = await flow.async_step_init({"issue_id": "removed_missing_calendar"})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unknown_entry"
