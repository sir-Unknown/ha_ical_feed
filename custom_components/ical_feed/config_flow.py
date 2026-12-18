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
from homeassistant.util import slugify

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
    CONF_SLUG,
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
        # Left empty, the link is named after the calendars.
        probatio.Optional(CONF_SLUG): TextSelector(),
        **_WINDOW_FIELDS,
    }
)

OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Optional(CONF_FEED_URL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.URL, read_only=True)
        ),
        probatio.Optional(CONF_WEBCAL_URL): TextSelector(
            TextSelectorConfig(read_only=True)
        ),
        probatio.Required(CONF_CALENDARS): _CALENDARS_SELECTOR,
        probatio.Required(CONF_SLUG): TextSelector(),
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
    MINOR_VERSION = 5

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
                title = _feed_title(self.hass, calendars)
                return self.async_create_entry(
                    title=title,
                    data={CONF_SECRET: generate_secret()},
                    options={
                        CONF_CALENDARS: calendars,
                        CONF_SLUG: _slug(user_input.get(CONF_SLUG) or title),
                        CONF_PAST_DAYS: user_input[CONF_PAST_DAYS],
                        CONF_FUTURE_DAYS: user_input[CONF_FUTURE_DAYS],
                        CONF_EVENT_TYPES: EventTypes.ALL,
                        CONF_SKIP_TENTATIVE: False,
                        CONF_SHOW_CALENDAR: False,
                        CONF_PRIVATE: False,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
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
            slug = _slug(user_input[CONF_SLUG])
            if not user_input[CONF_CALENDARS]:
                errors[CONF_CALENDARS] = "no_selection"
            elif not slug:
                errors[CONF_SLUG] = "no_slug"
            else:
                return self.async_create_entry(
                    data={
                        CONF_CALENDARS: sorted(user_input[CONF_CALENDARS]),
                        CONF_SLUG: slug,
                        CONF_PAST_DAYS: user_input[CONF_PAST_DAYS],
                        CONF_FUTURE_DAYS: user_input[CONF_FUTURE_DAYS],
                        CONF_EVENT_TYPES: user_input[CONF_EVENT_TYPES],
                        CONF_SKIP_TENTATIVE: user_input[CONF_SKIP_TENTATIVE],
                        CONF_SHOW_CALENDAR: user_input[CONF_SHOW_CALENDAR],
                        CONF_PRIVATE: user_input[CONF_PRIVATE],
                    }
                )

        feed_url = build_feed_url(self.hass, self.config_entry)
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


def _slug(text: str) -> str:
    """Turn text into the file name of the feed, like `family-work`."""
    return slugify(text, separator="-")


def _feed_title(hass: HomeAssistant, calendars: list[str]) -> str:
    """Name a feed after its calendars."""
    return ", ".join(
        state.name if (state := hass.states.get(entity_id)) else entity_id
        for entity_id in calendars
    )
