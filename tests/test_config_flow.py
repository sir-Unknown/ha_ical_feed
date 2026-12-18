"""Tests for the config, options and reconfigure flows."""

from __future__ import annotations

from http import HTTPStatus

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ical_feed.const import (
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
    DOMAIN,
)

from .conftest import FAMILY, FEED_URL, SECRET, WORK


async def test_no_calendars(hass: HomeAssistant) -> None:
    """Without calendars there is nothing to publish."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_calendars"


@pytest.mark.parametrize(
    ("slug", "expected_slug"),
    [(None, "family-work"), ("", "family-work"), ("Gezin & Werk", "gezin-werk")],
)
@pytest.mark.usefixtures("calendars")
async def test_user_flow(
    hass: HomeAssistant, slug: str | None, expected_slug: str
) -> None:
    """A feed of several calendars is named after them."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CALENDARS: [], CONF_PAST_DAYS: 3, CONF_FUTURE_DAYS: 60},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_CALENDARS: "no_selection"}

    user_input = {
        CONF_CALENDARS: [WORK, FAMILY],
        CONF_PAST_DAYS: 3,
        CONF_FUTURE_DAYS: 60,
    }
    if slug is not None:
        user_input[CONF_SLUG] = slug
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Family, Work"
    assert len(result["data"][CONF_SECRET]) == 43
    assert result["options"] == {
        CONF_CALENDARS: [FAMILY, WORK],
        CONF_SLUG: expected_slug,
        CONF_PAST_DAYS: 3,
        CONF_FUTURE_DAYS: 60,
        CONF_EVENT_TYPES: "all",
        CONF_SKIP_TENTATIVE: False,
        CONF_SHOW_CALENDAR: False,
        CONF_PRIVATE: False,
    }
    entry = result["result"]
    assert entry.minor_version == 5


@pytest.mark.usefixtures("loaded_entry")
async def test_user_flow_duplicate(hass: HomeAssistant) -> None:
    """The same calendars can only be published once."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CALENDARS: [WORK, FAMILY], CONF_PAST_DAYS: 3, CONF_FUTURE_DAYS: 60},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """The options show the feed URL and change the feed."""
    hass.config.external_url = "https://example.com"
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["data_schema"] is not None
    suggested = {
        key.schema: key.description["suggested_value"]
        for key in result["data_schema"].schema
    }
    assert suggested[CONF_FEED_URL] == f"https://example.com{FEED_URL}"
    assert suggested[CONF_WEBCAL_URL] == f"webcal://example.com{FEED_URL}"
    assert suggested[CONF_CALENDARS] == [FAMILY, WORK]
    assert suggested[CONF_SLUG] == "family"
    assert suggested[CONF_PRIVATE] is False

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_CALENDARS: [], CONF_SLUG: "x", CONF_PAST_DAYS: 1, CONF_FUTURE_DAYS: 2},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_CALENDARS: "no_selection"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_CALENDARS: [WORK], CONF_SLUG: "", CONF_PAST_DAYS: 1, CONF_FUTURE_DAYS: 2},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_SLUG: "no_slug"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_FEED_URL: "https://example.com/changed",
            CONF_CALENDARS: [WORK],
            CONF_SLUG: "Werk Agenda",
            CONF_PAST_DAYS: 1,
            CONF_FUTURE_DAYS: 2,
            CONF_EVENT_TYPES: "all_day",
            CONF_SKIP_TENTATIVE: True,
            CONF_SHOW_CALENDAR: True,
            CONF_PRIVATE: True,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry.options == {
        CONF_CALENDARS: [WORK],
        CONF_SLUG: "werk-agenda",
        CONF_PAST_DAYS: 1,
        CONF_FUTURE_DAYS: 2,
        CONF_EVENT_TYPES: "all_day",
        CONF_SKIP_TENTATIVE: True,
        CONF_SHOW_CALENDAR: True,
        CONF_PRIVATE: True,
    }
    assert loaded_entry.data == {CONF_SECRET: SECRET}
    # Only the new link name leads to the feed.
    client = await hass_client_no_auth()
    assert (await client.get(FEED_URL)).status == HTTPStatus.NOT_FOUND
    new_url = f"/ical/{SECRET}/werk-agenda.ics"
    assert (await client.get(new_url)).status == HTTPStatus.OK


async def test_reconfigure_replaces_secret(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """After reconfiguring, only the new feed URL works."""
    result = await loaded_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"] == {"entry": "Family, Work"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    new_secret = loaded_entry.data[CONF_SECRET]
    assert new_secret != SECRET
    client = await hass_client_no_auth()
    assert (await client.get(FEED_URL)).status == HTTPStatus.GONE
    new_url = f"/ical/{new_secret}/family.ics"
    assert (await client.get(new_url)).status == HTTPStatus.OK
