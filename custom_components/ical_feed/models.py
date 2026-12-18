"""Runtime data of the iCal feed integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from homeassistant.config_entries import ConfigEntry


@dataclass(slots=True)
class FeedCache:
    """A generated feed, reused for a short time."""

    payload: str
    etag: str
    last_modified: datetime
    expires_at: float


@dataclass(slots=True)
class ICalFeedData:
    """State of one feed while its config entry is loaded."""

    cache: FeedCache | None = None
    # Calendars whose last fetch failed, so their recovery is logged once.
    unavailable: set[str] = field(default_factory=set)
    # Shows in the diagnostics whether calendar apps poll the feed.
    last_request: datetime | None = None
    last_user_agent: str | None = None


type ICalFeedConfigEntry = ConfigEntry[ICalFeedData]
