"""Tests for setting up feeds and tracking their calendars."""

from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry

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

from .conftest import FAMILY, SECRET, WORK

ISSUE = "missing_calendar"


def _issue(hass: HomeAssistant, entry: MockConfigEntry) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(
        DOMAIN, f"{entry.entry_id}_missing_calendar"
    )


@pytest.mark.usefixtures("calendars")
async def test_migrate_settings_to_options(hass: HomeAssistant) -> None:
    """Feeds of version 1.1 move their settings to the options."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Work",
        data={
            CONF_CALENDARS: [WORK],
            CONF_PAST_DAYS: 2,
            CONF_FUTURE_DAYS: 5,
            CONF_SECRET: SECRET,
        },
        version=1,
        minor_version=1,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.minor_version == 8
    assert entry.data == {CONF_SECRET: SECRET}
    assert entry.options == {
        CONF_CALENDARS: [WORK],
        CONF_PAST_DAYS: 2,
        CONF_FUTURE_DAYS: 5,
        CONF_SHOW_CALENDAR: False,
        CONF_PRIVATE: False,
        CONF_EVENT_TYPES: "all",
        CONF_SKIP_TENTATIVE: False,
    }


@pytest.mark.parametrize(
    ("data", "link_name_options", "minor_version"),
    [
        # Version 1.6 kept the link name in the data, 1.5 and before in the options.
        ({CONF_SECRET: SECRET, "slug": "werk"}, {}, 6),
        ({CONF_SECRET: SECRET}, {"slug": "werk"}, 5),
    ],
)
@pytest.mark.usefixtures("calendars")
async def test_migrate_drops_link_name(
    hass: HomeAssistant,
    data: dict[str, str],
    link_name_options: dict[str, str],
    minor_version: int,
) -> None:
    """Every feed is served as `feeds.ics`, so a chosen link name is dropped."""
    options = {
        CONF_CALENDARS: [WORK],
        CONF_PAST_DAYS: 2,
        CONF_FUTURE_DAYS: 5,
        CONF_SHOW_CALENDAR: True,
        CONF_PRIVATE: False,
        CONF_EVENT_TYPES: "timed",
        CONF_SKIP_TENTATIVE: True,
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Work",
        data=data,
        options={**options, **link_name_options},
        version=1,
        minor_version=minor_version,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.minor_version == 8
    assert entry.data == {CONF_SECRET: SECRET}
    assert entry.options == options


@pytest.mark.usefixtures("calendars")
async def test_migrate_removes_device(
    hass: HomeAssistant, device_registry: dr.DeviceRegistry
) -> None:
    """The sensor of an older feed leaves its device, which is removed."""
    entry = MockConfigEntry(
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
        minor_version=7,
    )
    entry.add_to_hass(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)}
    )
    entity = er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}_last_request",
        config_entry=entry,
        device_id=device.id,
    )

    await hass.config_entries.async_setup(entry.entry_id)

    assert entry.minor_version == 8
    assert device_registry.async_get(device.id) is None
    assert er.async_get(hass).async_get(entity.entity_id).device_id is None  # type: ignore[union-attr]


async def test_unload(hass: HomeAssistant, loaded_entry: MockConfigEntry) -> None:
    """Unloading a feed removes its issue."""
    hass.config_entries.async_update_entry(
        loaded_entry,
        options={**loaded_entry.options, CONF_CALENDARS: ["calendar.gone"]},
    )
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    assert _issue(hass, loaded_entry) is not None

    await hass.config_entries.async_unload(loaded_entry.entry_id)

    assert loaded_entry.state is ConfigEntryState.NOT_LOADED
    assert _issue(hass, loaded_entry) is None


async def test_missing_calendar(
    hass: HomeAssistant, config_entry: MockConfigEntry, calendars: None
) -> None:
    """A calendar without registry entry or state is missing."""
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry,
        options={**config_entry.options, CONF_CALENDARS: [WORK, "calendar.gone"]},
    )

    await hass.config_entries.async_setup(config_entry.entry_id)

    issue = _issue(hass, config_entry)
    assert issue is not None
    assert issue.translation_key == ISSUE
    assert issue.is_fixable
    assert issue.data == {"entry_id": config_entry.entry_id}
    assert issue.translation_placeholders == {
        "entry": "Family, Work",
        "calendars": "calendar.gone",
    }


async def test_disabled_and_removed_calendar(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    loaded_entry: MockConfigEntry,
) -> None:
    """Disabling or removing a calendar raises an issue; enabling clears it."""
    assert _issue(hass, loaded_entry) is None

    entity_registry.async_update_entity(WORK, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    issue = _issue(hass, loaded_entry)
    assert issue is not None
    assert issue.translation_placeholders == {
        "entry": "Family, Work",
        "calendars": WORK,
    }

    entity_registry.async_update_entity(WORK, disabled_by=None)
    await hass.async_block_till_done()
    assert _issue(hass, loaded_entry) is None

    entity_registry.async_remove(WORK)
    await hass.async_block_till_done()
    assert _issue(hass, loaded_entry) is not None


async def test_renamed_calendar(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    loaded_entry: MockConfigEntry,
) -> None:
    """A renamed calendar stays in the feed."""
    entity_registry.async_update_entity(WORK, new_entity_id="calendar.office")
    await hass.async_block_till_done()

    assert loaded_entry.options[CONF_CALENDARS] == [FAMILY, "calendar.office"]
    assert loaded_entry.state is ConfigEntryState.LOADED
    assert _issue(hass, loaded_entry) is None
