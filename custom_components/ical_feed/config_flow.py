"""Config flow for the iCal feed integration."""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_CALENDARS,
    CONF_EVENT_TYPES,
    CONF_FEED_URL,
    CONF_FUTURE_DAYS,
    CONF_PAST_DAYS,
    CONF_PRIVATE,
    CONF_SECRET,
    CONF_SHOW_CALENDAR,
    CONF_SKIP_TENTATIVE,
    CONF_WEBCAL_URL,
    DEFAULT_FUTURE_DAYS,
    DEFAULT_PAST_DAYS,
    DOMAIN,
    MAX_DAYS,
    EventTypes,
)
from .store import DATA_RETIRED_SECRETS
from .util import build_feed_url, build_webcal_url, generate_secret

_DAYS_SELECTOR = probatio.All(
    NumberSelector(
        NumberSelectorConfig(min=0, max=MAX_DAYS, step=1, mode=NumberSelectorMode.BOX)
    ),
    probatio.Coerce(int),
)

_CALENDARS_SELECTOR = EntitySelector(
    EntitySelectorConfig(domain="calendar", multiple=True)
)
_WINDOW_FIELDS = {
    probatio.Required(CONF_PAST_DAYS, default=DEFAULT_PAST_DAYS): _DAYS_SELECTOR,
    probatio.Required(CONF_FUTURE_DAYS, default=DEFAULT_FUTURE_DAYS): _DAYS_SELECTOR,
}

USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_CALENDARS): _CALENDARS_SELECTOR,
        **_WINDOW_FIELDS,
    }
)

_URL_FIELDS = {
    probatio.Optional(CONF_FEED_URL): TextSelector(
        TextSelectorConfig(type=TextSelectorType.URL, read_only=True)
    ),
    probatio.Optional(CONF_WEBCAL_URL): TextSelector(
        TextSelectorConfig(read_only=True)
    ),
}

FEED_SCHEMA = probatio.Schema(_URL_FIELDS)

OPTIONS_SCHEMA = probatio.Schema(
    {
        **_URL_FIELDS,
        probatio.Required(CONF_CALENDARS): _CALENDARS_SELECTOR,
        **_WINDOW_FIELDS,
        probatio.Required(CONF_EVENT_TYPES, default=EventTypes.ALL): SelectSelector(
            SelectSelectorConfig(
                options=list(EventTypes),
                mode=SelectSelectorMode.LIST,
                translation_key=CONF_EVENT_TYPES,
            )
        ),
        probatio.Required(CONF_SKIP_TENTATIVE, default=False): BooleanSelector(),
        probatio.Required(CONF_SHOW_CALENDAR, default=False): BooleanSelector(),
        probatio.Required(CONF_PRIVATE, default=False): BooleanSelector(),
    }
)


class ICalFeedConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create an iCal feed."""

    VERSION = 1
    MINOR_VERSION = 8

    def __init__(self) -> None:
        """Hold the new feed while its link is shown."""
        self._title = ""
        self._secret = ""
        self._options: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the calendars and the time window of a new feed."""
        if not self.hass.states.async_entity_ids("calendar"):
            return self.async_abort(reason="no_calendars")

        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input[CONF_CALENDARS]:
                errors[CONF_CALENDARS] = "no_selection"
            else:
                calendars = sorted(user_input[CONF_CALENDARS])
                self._async_abort_entries_match({CONF_CALENDARS: calendars})
                self._title = _feed_title(self.hass, calendars)
                self._secret = generate_secret()
                self._options = {
                    CONF_CALENDARS: calendars,
                    CONF_PAST_DAYS: user_input[CONF_PAST_DAYS],
                    CONF_FUTURE_DAYS: user_input[CONF_FUTURE_DAYS],
                    CONF_EVENT_TYPES: EventTypes.ALL,
                    CONF_SKIP_TENTATIVE: False,
                    CONF_SHOW_CALENDAR: False,
                    CONF_PRIVATE: False,
                }
                return await self.async_step_feed()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_feed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the link of the new feed, then create it."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._title,
                # The link never changes, so it is part of the entry data.
                data={CONF_SECRET: self._secret},
                options=self._options,
            )

        feed_url = build_feed_url(self.hass, self._secret)
        return self.async_show_form(
            step_id="feed",
            data_schema=self.add_suggested_values_to_schema(
                FEED_SCHEMA,
                {
                    CONF_FEED_URL: feed_url,
                    CONF_WEBCAL_URL: build_webcal_url(feed_url),
                },
            ),
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Replace the secret, so the old feed URL stops working."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            # A disabled feed may be the only one, with nothing set up.
            if retired := self.hass.data.get(DATA_RETIRED_SECRETS):
                retired.async_retire(entry.data[CONF_SECRET])
            return self.async_update_reload_and_abort(
                entry, data_updates={CONF_SECRET: generate_secret()}
            )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=probatio.Schema({}),
            description_placeholders={"entry": entry.title},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ICalFeedOptionsFlow:
        """Return the options flow."""
        return ICalFeedOptionsFlow()


class ICalFeedOptionsFlow(OptionsFlowWithReload):
    """Show the feed URL and change the calendars and time window."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the feed options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input[CONF_CALENDARS]:
                errors[CONF_CALENDARS] = "no_selection"
            else:
                return self.async_create_entry(
                    data={
                        CONF_CALENDARS: sorted(user_input[CONF_CALENDARS]),
                        CONF_PAST_DAYS: user_input[CONF_PAST_DAYS],
                        CONF_FUTURE_DAYS: user_input[CONF_FUTURE_DAYS],
                        CONF_EVENT_TYPES: user_input[CONF_EVENT_TYPES],
                        CONF_SKIP_TENTATIVE: user_input[CONF_SKIP_TENTATIVE],
                        CONF_SHOW_CALENDAR: user_input[CONF_SHOW_CALENDAR],
                        CONF_PRIVATE: user_input[CONF_PRIVATE],
                    }
                )

        feed_url = build_feed_url(self.hass, self.config_entry.data[CONF_SECRET])
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA,
                {
                    **self.config_entry.options,
                    **(user_input or {}),
                    CONF_FEED_URL: feed_url,
                    CONF_WEBCAL_URL: build_webcal_url(feed_url),
                },
            ),
            errors=errors,
        )


def _feed_title(hass: HomeAssistant, calendars: list[str]) -> str:
    """Name a feed after its calendars."""
    return ", ".join(
        state.name if (state := hass.states.get(entity_id)) else entity_id
        for entity_id in calendars
    )
