"""Diagnostics for the iCal feed integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_CALENDARS, CONF_SECRET
from .models import ICalFeedConfigEntry
from .util import build_feed_url, mask_feed_url

TO_REDACT = {CONF_SECRET}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ICalFeedConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a feed."""
    data = entry.runtime_data
    return {
        "data": async_redact_data(entry.data, TO_REDACT),
        "options": dict(entry.options),
        "feed_url": mask_feed_url(build_feed_url(hass, entry.data[CONF_SECRET])),
        "calendars": {
            entity_id: state.state if (state := hass.states.get(entity_id)) else None
            for entity_id in entry.options[CONF_CALENDARS]
        },
        "unavailable_calendars": sorted(data.unavailable),
        "last_request": data.last_request.isoformat() if data.last_request else None,
        "last_user_agent": data.last_user_agent,
    }
