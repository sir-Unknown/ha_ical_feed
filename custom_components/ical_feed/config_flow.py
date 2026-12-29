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
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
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
    DEFAULT_NAME,
    DEFAULT_PAST_DAYS,
    DOMAIN,
    MAX_DAYS,
    EventTypes,
)
from .log_filter import async_redact_secret, async_unredact_secret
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

_NAME_SELECTOR = TextSelector()

USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): _NAME_SELECTOR,
        probatio.Required(CONF_CALENDARS): _CALENDARS_SELECTOR,
        **_WINDOW_FIELDS,
    }
)

# The whole link shows on several lines, so it is easy to select and copy.
_URL_SELECTOR = TextSelector(TextSelectorConfig(multiline=True, read_only=True))
_URL_FIELDS = {
    probatio.Optional(CONF_FEED_URL): _URL_SELECTOR,
    probatio.Optional(CONF_WEBCAL_URL): _URL_SELECTOR,
}

FEED_SCHEMA = probatio.Schema(_URL_FIELDS)

OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): _NAME_SELECTOR,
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
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "no_name"
            if not user_input[CONF_CALENDARS]:
                errors[CONF_CALENDARS] = "no_selection"
            if not errors:
                calendars = sorted(user_input[CONF_CALENDARS])
                self._async_abort_entries_match({CONF_CALENDARS: calendars})
                self._title = name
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
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA, {CONF_NAME: DEFAULT_NAME, **(user_input or {})}
            ),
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
            old_secret = entry.data[CONF_SECRET]
            new_secret = generate_secret()
            # A disabled feed is not set up again, so redact its new secret here.
            async_unredact_secret(old_secret)
            async_redact_secret(new_secret)
            # A disabled feed may be the only one, with nothing set up.
            if retired := self.hass.data.get(DATA_RETIRED_SECRETS):
                retired.async_retire(old_secret)
            return self.async_update_reload_and_abort(
                entry, data_updates={CONF_SECRET: new_secret}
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
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "no_name"
            if not user_input[CONF_CALENDARS]:
                errors[CONF_CALENDARS] = "no_selection"
            if not errors:
                options = {
                    CONF_CALENDARS: sorted(user_input[CONF_CALENDARS]),
                    CONF_PAST_DAYS: user_input[CONF_PAST_DAYS],
                    CONF_FUTURE_DAYS: user_input[CONF_FUTURE_DAYS],
                    CONF_EVENT_TYPES: user_input[CONF_EVENT_TYPES],
                    CONF_SKIP_TENTATIVE: user_input[CONF_SKIP_TENTATIVE],
                    CONF_SHOW_CALENDAR: user_input[CONF_SHOW_CALENDAR],
                    CONF_PRIVATE: user_input[CONF_PRIVATE],
                }
                if name != self.config_entry.title:
                    self.hass.config_entries.async_update_entry(
                        self.config_entry, title=name
                    )
                    # The sensor is named after the feed. Changed options reload
                    # the feed anyway; a new name alone does not.
                    if options == dict(self.config_entry.options):
                        self.hass.config_entries.async_schedule_reload(
                            self.config_entry.entry_id
                        )
                return self.async_create_entry(data=options)

        feed_url = build_feed_url(self.hass, self.config_entry.data[CONF_SECRET])
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA,
                {
                    CONF_NAME: self.config_entry.title,
                    **self.config_entry.options,
                    **(user_input or {}),
                    CONF_FEED_URL: feed_url,
                    CONF_WEBCAL_URL: build_webcal_url(feed_url),
                },
            ),
            errors=errors,
        )
