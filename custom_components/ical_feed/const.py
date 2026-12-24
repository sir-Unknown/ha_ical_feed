"""Constants for the iCal feed integration."""

from enum import StrEnum

DOMAIN = "ical_feed"

CONF_CALENDARS = "calendars"
CONF_EVENT_TYPES = "event_types"
CONF_FEED_URL = "feed_url"
CONF_FUTURE_DAYS = "future_days"
CONF_PAST_DAYS = "past_days"
CONF_PRIVATE = "private"
CONF_SECRET = "secret"
CONF_SHOW_CALENDAR = "show_calendar_name"
CONF_SKIP_TENTATIVE = "skip_tentative"
CONF_WEBCAL_URL = "webcal_url"

FEED_PATH = "/api/ical_feed"
# The file name is the same for every feed: the secret tells them apart.
FEED_FILE = "feeds.ics"

DEFAULT_NAME = "iCal feed"

# Default window used to fetch events for the feed.
DEFAULT_PAST_DAYS = 7
DEFAULT_FUTURE_DAYS = 30
MAX_DAYS = 365


class EventTypes(StrEnum):
    """Which events a feed includes."""

    ALL = "all"
    TIMED = "timed"
    ALL_DAY = "all_day"


def signal_feed_requested(entry_id: str) -> str:
    """Return the signal sent when a calendar app requests a feed."""
    return f"{DOMAIN}_{entry_id}_requested"
