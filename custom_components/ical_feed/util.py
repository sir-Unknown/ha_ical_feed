"""Utilities for the iCal feed integration."""

from __future__ import annotations

import secrets

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .const import CONF_SECRET, CONF_SLUG, FEED_PATH, ICAL_EXTENSION


def generate_secret() -> str:
    """Create a 256-bit URL-safe secret for the feed URL."""
    return secrets.token_urlsafe(32)


def build_feed_url(hass: HomeAssistant, entry: ConfigEntry) -> str:
    """Return the URL of a feed, preferably the external one."""
    secret = entry.data[CONF_SECRET]
    path = f"{FEED_PATH}/{secret}/{entry.options[CONF_SLUG]}{ICAL_EXTENSION}"
    try:
        base_url = get_url(hass, allow_ip=True, prefer_external=True)
    except NoURLAvailableError:
        return path
    return f"{base_url}{path}"


def build_webcal_url(url: str) -> str | None:
    """Return the link that opens a subscription in calendar apps."""
    for scheme in ("https://", "http://"):
        if url.startswith(scheme):
            return f"webcal://{url.removeprefix(scheme)}"
    return None


def mask_feed_url(url: str) -> str:
    """Hide all but the edges of the secret in a feed URL."""
    prefix, marker, remainder = url.partition(f"{FEED_PATH}/")
    secret, slash, rest = remainder.partition("/")
    if not marker or not slash:
        return url
    masked = f"{secret[:4]}…{secret[-4:]}" if len(secret) > 8 else "***"
    return f"{prefix}{marker}{masked}/{rest}"
