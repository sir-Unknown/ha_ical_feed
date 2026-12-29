"""HTTP endpoint that serves the calendars as an iCal feed."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime
from email.utils import format_datetime, parsedate_to_datetime
from time import monotonic

from aiohttp import hdrs, web
from homeassistant.components.http.ban import process_wrong_login
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.http import (
    MIN_COMPRESSED_RESPONSE_SIZE,
    HomeAssistantView,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_SECRET,
    DOMAIN,
    FEED_FILE,
    FEED_PATH,
    signal_feed_requested,
)
from .feed import async_collect_feed
from .models import FeedCache, ICalFeedConfigEntry
from .store import RetiredSecrets

ICAL_CONTENT_TYPE = "text/calendar"
# Calendar apps poll; a short cache keeps bursts of requests cheap.
CACHE_TTL = 30.0
# A fixed stamp, so the ETag only changes with the events.
_CONTENT_STAMP = datetime(2000, 1, 1, tzinfo=UTC)


class ICalFeedView(HomeAssistantView):
    """Serve the feeds; the secret in the path replaces authentication."""

    name = "api:ical_feed"
    requires_auth = False
    url = f"{FEED_PATH}/{{secret}}/{FEED_FILE}"

    def __init__(self, hass: HomeAssistant, retired: RetiredSecrets) -> None:
        """Store the Home Assistant instance and the replaced secrets."""
        self.hass = hass
        self._retired = retired

    async def get(self, request: web.Request, secret: str) -> web.Response:
        """Return the iCal feed that belongs to the secret."""
        if (entry := _find_entry(self.hass, secret)) is None:
            if secret in self._retired:
                # Tell calendar apps the link was replaced on purpose.
                raise web.HTTPGone
            # Guessing secrets counts toward the IP ban of Home Assistant.
            await process_wrong_login(request)
            raise web.HTTPNotFound
        if entry.state is not ConfigEntryState.LOADED:
            # A disabled or failed feed keeps its link; this is no wrong login.
            raise web.HTTPServiceUnavailable

        data = entry.runtime_data
        data.last_request = dt_util.utcnow()
        data.last_user_agent = request.headers.get(hdrs.USER_AGENT)
        async_dispatcher_send(
            self.hass, signal_feed_requested(entry.entry_id), data.last_request
        )
        if (cache := data.cache) is None or cache.expires_at <= monotonic():
            document = await async_collect_feed(self.hass, entry)
            content = document.render(_CONTENT_STAMP)
            etag = f'"{hashlib.sha256(content.encode()).hexdigest()}"'
            if cache is not None and cache.etag == etag:
                # Unchanged events keep their date, so clients can revalidate.
                cache.expires_at = monotonic() + CACHE_TTL
            else:
                stamp = dt_util.utcnow().replace(microsecond=0)
                cache = data.cache = FeedCache(
                    document.render(stamp), etag, stamp, monotonic() + CACHE_TTL
                )

        headers = {
            hdrs.ETAG: cache.etag,
            hdrs.LAST_MODIFIED: format_datetime(cache.last_modified, usegmt=True),
            hdrs.CACHE_CONTROL: "private, max-age=0, must-revalidate",
        }
        if _is_not_modified(request, cache):
            return web.Response(status=web.HTTPNotModified.status_code, headers=headers)
        response = web.Response(
            text=cache.payload,
            content_type=ICAL_CONTENT_TYPE,
            charset="utf-8",
            headers=headers,
            zlib_executor_size=32768,
        )
        if len(cache.payload) > MIN_COMPRESSED_RESPONSE_SIZE:
            response.enable_compression()
        return response

    # Some calendar apps check a feed with HEAD; aiohttp leaves out the body.
    head = get


def _find_entry(hass: HomeAssistant, secret: str) -> ICalFeedConfigEntry | None:
    """Return the feed that uses the secret, loaded or not."""
    secret_bytes = secret.encode()
    entry: ICalFeedConfigEntry
    for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=False):
        # Bytes, since `compare_digest` rejects non-ASCII strings.
        if secrets.compare_digest(entry.data[CONF_SECRET].encode(), secret_bytes):
            return entry
    return None


def _is_not_modified(request: web.Request, cache: FeedCache) -> bool:
    """Return whether the client already has the current feed."""
    if if_none_match := request.headers.get(hdrs.IF_NONE_MATCH):
        # If-None-Match takes precedence over If-Modified-Since (RFC 9110).
        tags = {tag.strip() for tag in if_none_match.split(",")}
        return "*" in tags or cache.etag in tags

    if if_modified_since := request.headers.get(hdrs.IF_MODIFIED_SINCE):
        try:
            since = parsedate_to_datetime(if_modified_since)
        except TypeError, ValueError:
            return False
        if since.tzinfo is None:
            since = since.replace(tzinfo=dt_util.UTC)
        return cache.last_modified <= since

    return False
