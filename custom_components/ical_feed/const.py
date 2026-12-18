"""Constants for the iCal feed integration."""

DOMAIN = "ical_feed"

CONF_CALENDARS = "calendars"
CONF_FEED_URL = "feed_url"
CONF_FUTURE_DAYS = "future_days"
CONF_PAST_DAYS = "past_days"
CONF_SECRET = "secret"
CONF_SLUG = "slug"

FEED_PATH = "/ical"
ICAL_EXTENSION = ".ics"
# The file name of feeds created before it could be chosen.
LEGACY_SLUG = "feed"

# Default window used to fetch events for the feed.
DEFAULT_PAST_DAYS = 7
DEFAULT_FUTURE_DAYS = 30
MAX_DAYS = 365
