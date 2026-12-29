"""Serve Home Assistant calendars as a read-only iCal feed."""

from __future__ import annotations

import logging

from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_entity_registry_updated_event
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_CALENDARS,
    CONF_EVENT_TYPES,
    CONF_FUTURE_DAYS,
    CONF_PAST_DAYS,
    CONF_PRIVATE,
    CONF_SECRET,
    CONF_SHOW_CALENDAR,
    CONF_SKIP_TENTATIVE,
    DEFAULT_FUTURE_DAYS,
    DEFAULT_PAST_DAYS,
    DOMAIN,
    EventTypes,
)
from .http import ICalFeedView
from .log_filter import async_redact_secret, async_unredact_secret
from .models import ICalFeedConfigEntry, ICalFeedData
from .store import DATA_RETIRED_SECRETS, RetiredSecrets

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the feed endpoint shared by all feeds."""
    retired = RetiredSecrets(hass)
    await retired.async_load()
    hass.data[DATA_RETIRED_SECRETS] = retired
    # Disabled feeds are never set up, but their links still open them.
    for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=False):
        async_redact_secret(entry.data[CONF_SECRET])
    hass.http.register_view(ICalFeedView(hass, retired))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ICalFeedConfigEntry) -> None:
    """Set up an iCal feed."""
    # Feeds added after the integration was set up.
    async_redact_secret(entry.data[CONF_SECRET])
    entry.runtime_data = ICalFeedData()

    @callback
    def _async_check(_: HomeAssistant) -> None:
        async_check_missing_calendars(hass, entry)

    @callback
    def _async_registry_updated(
        event: Event[er.EventEntityRegistryUpdatedData],
    ) -> None:
        data = event.data
        if data["action"] == "update" and "old_entity_id" in data:
            _async_follow_rename(hass, entry, data["old_entity_id"], data["entity_id"])
            return
        async_check_missing_calendars(hass, entry)

    entry.async_on_unload(
        async_track_entity_registry_updated_event(
            hass, entry.options[CONF_CALENDARS], _async_registry_updated
        )
    )
    # Calendars set up in YAML only get a state once Home Assistant started.
    entry.async_on_unload(async_at_started(hass, _async_check))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(hass: HomeAssistant, entry: ICalFeedConfigEntry) -> None:
    """Unload an iCal feed."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    # A disabled or deleted feed no longer needs its calendars.
    ir.async_delete_issue(hass, DOMAIN, missing_calendar_issue_id(entry.entry_id))


async def async_remove_entry(hass: HomeAssistant, entry: ICalFeedConfigEntry) -> None:
    """Recognize the link of a deleted feed."""
    secret = entry.data[CONF_SECRET]
    async_unredact_secret(secret)
    # Without loaded feeds, the integration itself may not be set up.
    if retired := hass.data.get(DATA_RETIRED_SECRETS):
        retired.async_retire(secret)


async def async_migrate_entry(hass: HomeAssistant, entry: ICalFeedConfigEntry) -> None:
    """Migrate a feed to the current version."""
    if entry.minor_version < 2:
        # The settings moved from the entry data to its options.
        data = dict(entry.data)
        options = {
            CONF_CALENDARS: data.pop(CONF_CALENDARS, []),
            CONF_PAST_DAYS: data.pop(CONF_PAST_DAYS, DEFAULT_PAST_DAYS),
            CONF_FUTURE_DAYS: data.pop(CONF_FUTURE_DAYS, DEFAULT_FUTURE_DAYS),
        }
        hass.config_entries.async_update_entry(
            entry, data=data, options=options, minor_version=2
        )
    if entry.minor_version < 4:
        hass.config_entries.async_update_entry(
            entry,
            options={
                **entry.options,
                CONF_SHOW_CALENDAR: False,
                CONF_PRIVATE: False,
            },
            minor_version=4,
        )
    if entry.minor_version < 5:
        hass.config_entries.async_update_entry(
            entry,
            options={
                **entry.options,
                CONF_EVENT_TYPES: EventTypes.ALL,
                CONF_SKIP_TENTATIVE: False,
            },
            minor_version=5,
        )
    if entry.minor_version < 7:
        # Every feed is served as `feeds.ics`; names chosen before are dropped.
        data = {k: v for k, v in entry.data.items() if k != "slug"}
        options = {k: v for k, v in entry.options.items() if k != "slug"}
        hass.config_entries.async_update_entry(
            entry, data=data, options=options, minor_version=7
        )
    if entry.minor_version < 8:
        # The sensor no longer belongs to a device.
        device_registry = dr.async_get(hass)
        if device := device_registry.async_get_device(
            identifiers={(DOMAIN, entry.entry_id)}
        ):
            device_registry.async_remove_device(device.id)
        hass.config_entries.async_update_entry(entry, minor_version=8)


def missing_calendar_issue_id(entry_id: str) -> str:
    """Return the id of the missing calendar issue of a feed."""
    return f"{entry_id}_missing_calendar"


@callback
def _async_follow_rename(
    hass: HomeAssistant, entry: ICalFeedConfigEntry, old_id: str, new_id: str
) -> None:
    """Keep a renamed calendar in the feed."""
    calendars = [
        new_id if entity_id == old_id else entity_id
        for entity_id in entry.options[CONF_CALENDARS]
    ]
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_CALENDARS: calendars}
    )
    hass.config_entries.async_schedule_reload(entry.entry_id)


@callback
def async_check_missing_calendars(
    hass: HomeAssistant, entry: ICalFeedConfigEntry
) -> None:
    """Create or clear a repair issue for calendars that are gone."""
    registry = er.async_get(hass)
    missing = [
        entity_id
        for entity_id in entry.options[CONF_CALENDARS]
        if (
            registry_entry.disabled
            if (registry_entry := registry.async_get(entity_id))
            else hass.states.get(entity_id) is None
        )
    ]

    issue_id = missing_calendar_issue_id(entry.entry_id)
    if not missing:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return

    _LOGGER.debug("Calendars of %s are missing: %s", entry.title, missing)
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        data={"entry_id": entry.entry_id},
        is_fixable=True,
        severity=ir.IssueSeverity.ERROR,
        translation_key="missing_calendar",
        translation_placeholders={
            "entry": entry.title,
            "calendars": ", ".join(missing),
        },
    )
