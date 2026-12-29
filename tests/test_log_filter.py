"""Tests for keeping the secrets of feed links out of the logs."""

from __future__ import annotations

import logging
from http import HTTPStatus

import pytest
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ical_feed.const import CONF_SECRET, DOMAIN
from custom_components.ical_feed.log_filter import REDACTED

from .conftest import FEED_URL, SECRET

# The filter goes on the log handlers when a feed is set up, and pytest gives
# each test phase its own handler: set up the feeds inside the tests.
pytestmark = pytest.mark.usefixtures("calendars")


async def _async_setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_request_is_redacted(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Home Assistant logs each request without the secret in its path."""
    await _async_setup(hass, config_entry)
    client = await hass_client_no_auth()

    assert (await client.get(FEED_URL)).status == HTTPStatus.OK

    assert f"Serving /api/ical_feed/{REDACTED}/feeds.ics" in caplog.text
    assert SECRET not in caplog.text


async def test_traceback_is_redacted(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Other loggers and their tracebacks do not show the secret either."""
    await _async_setup(hass, config_entry)

    try:
        raise ValueError(FEED_URL)
    except ValueError:
        logging.getLogger("aiohttp.server").exception("Error handling %s", FEED_URL)

    assert f"Error handling /api/ical_feed/{REDACTED}/feeds.ics" in caplog.text
    assert f"ValueError: /api/ical_feed/{REDACTED}/feeds.ics" in caplog.text
    assert SECRET not in caplog.text


async def test_disabled_feed_is_redacted(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A feed that was disabled at startup keeps its secret out of the log."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_set_disabled_by(
        config_entry.entry_id, ConfigEntryDisabler.USER
    )
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Other",
        data={CONF_SECRET: "other-secret"},
        options=config_entry.options,
        version=1,
        minor_version=6,
    )
    await _async_setup(hass, other)
    client = await hass_client_no_auth()

    assert (await client.get(FEED_URL)).status == HTTPStatus.SERVICE_UNAVAILABLE

    assert f"Serving /api/ical_feed/{REDACTED}/feeds.ics" in caplog.text
    assert SECRET not in caplog.text


async def test_replaced_secret_is_not_redacted(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """After reconfiguring, the new secret is redacted and the old one not."""
    await _async_setup(hass, config_entry)
    result = await config_entry.start_reconfigure_flow(hass)
    await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    new_secret = config_entry.data[CONF_SECRET]
    client = await hass_client_no_auth()

    assert (await client.get(FEED_URL)).status == HTTPStatus.GONE
    new_url = f"/api/ical_feed/{new_secret}/feeds.ics"
    assert (await client.get(new_url)).status == HTTPStatus.OK

    assert f"Serving {FEED_URL}" in caplog.text
    assert new_secret not in caplog.text


async def test_deleted_secret_is_not_redacted(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The secret of a deleted feed no longer opens anything."""
    await _async_setup(hass, config_entry)
    await hass.config_entries.async_remove(config_entry.entry_id)

    logging.getLogger(__name__).warning("Old link %s", FEED_URL)

    assert f"Old link {FEED_URL}" in caplog.text
