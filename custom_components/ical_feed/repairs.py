"""Repairs for the iCal feed integration."""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant.components.repairs import RepairsFlow, RepairsFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import CONF_CALENDARS

_CALENDARS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_CALENDARS): EntitySelector(
            EntitySelectorConfig(domain="calendar", multiple=True)
        )
    }
)


class MissingCalendarFixFlow(RepairsFlow):
    """Choose new calendars for a feed whose calendars are gone."""

    def __init__(self, entry_id: str) -> None:
        """Remember the feed to fix."""
        self._entry_id = entry_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Start the repair.

        Home Assistant passes the issue ID as input, so the form is a next step.
        """
        return await self.async_step_calendars()

    async def async_step_calendars(
        self, user_input: dict[str, Any] | None = None
    ) -> RepairsFlowResult:
        """Choose the calendars of the feed."""
        if (entry := self.hass.config_entries.async_get_entry(self._entry_id)) is None:
            return self.async_abort(reason="unknown_entry")

        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input[CONF_CALENDARS]:
                errors[CONF_CALENDARS] = "no_selection"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    options={
                        **entry.options,
                        CONF_CALENDARS: sorted(user_input[CONF_CALENDARS]),
                    },
                )
                # Setting up the feed again checks the calendars again.
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_create_entry(data={})

        available = [
            entity_id
            for entity_id in entry.options[CONF_CALENDARS]
            if self.hass.states.get(entity_id) is not None
        ]
        missing = [
            entity_id
            for entity_id in entry.options[CONF_CALENDARS]
            if entity_id not in available
        ]
        return self.async_show_form(
            step_id="calendars",
            data_schema=self.add_suggested_values_to_schema(
                _CALENDARS_SCHEMA, user_input or {CONF_CALENDARS: available}
            ),
            description_placeholders={
                "entry": entry.title,
                "calendars": ", ".join(missing),
            },
            errors=errors,
        )


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Create the flow that fixes an issue."""
    assert data is not None
    return MissingCalendarFixFlow(str(data["entry_id"]))
