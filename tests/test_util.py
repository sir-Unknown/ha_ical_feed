"""Tests for the feed URL helpers."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ical_feed.const import CONF_SECRET
from custom_components.ical_feed.util import (
    build_feed_url,
    build_webcal_url,
    mask_feed_url,
)

from .conftest import FEED_URL


@pytest.mark.parametrize(
    ("internal_url", "external_url", "expected"),
    [
        (None, None, FEED_URL),
        ("http://192.168.1.2:8123", None, f"http://192.168.1.2:8123{FEED_URL}"),
        (
            "http://192.168.1.2:8123",
            "https://example.com",
            f"https://example.com{FEED_URL}",
        ),
    ],
)
def test_build_feed_url(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    internal_url: str | None,
    external_url: str | None,
    expected: str,
) -> None:
    """The feed URL prefers the external URL of Home Assistant."""
    hass.config.internal_url = internal_url
    hass.config.external_url = external_url

    assert build_feed_url(hass, config_entry.data[CONF_SECRET]) == expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://example.com/api/ical_feed/a/b.ics",
            "webcal://example.com/api/ical_feed/a/b.ics",
        ),
        (
            "http://192.168.1.2:8123/api/ical_feed/a/b.ics",
            "webcal://192.168.1.2:8123/api/ical_feed/a/b.ics",
        ),
        # Without a URL of Home Assistant, there is no link to open.
        ("/api/ical_feed/a/b.ics", None),
    ],
)
def test_build_webcal_url(url: str, expected: str | None) -> None:
    """The subscription link is the feed URL with the webcal scheme."""
    assert build_webcal_url(url) == expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://example.com/api/ical_feed/abcdefghijkl/feeds.ics",
            "https://example.com/api/ical_feed/abcd…ijkl/feeds.ics",
        ),
        ("/api/ical_feed/abcdefgh/feeds.ics", "/api/ical_feed/***/feeds.ics"),
        (
            "https://example.com/other/abcdefghijkl",
            "https://example.com/other/abcdefghijkl",
        ),
        ("/api/ical_feed/abcdefghijkl", "/api/ical_feed/abcdefghijkl"),
    ],
)
def test_mask_feed_url(url: str, expected: str) -> None:
    """Only the edges of a long secret remain visible."""
    assert mask_feed_url(url) == expected
