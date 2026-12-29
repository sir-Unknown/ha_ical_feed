"""Write calendar events as an iCal feed (RFC 5545).

This package does not know Home Assistant: it imports nothing from it, nor from
the integration around it. So it can move to a library of its own.
CONTRIBUTING.md explains why it does not use an existing library.
"""

from .event import Event, sort_key
from .render import FeedDocument
from .series import combine_series

__all__ = ["Event", "FeedDocument", "combine_series", "sort_key"]
