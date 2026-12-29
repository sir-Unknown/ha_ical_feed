"""Keep the secrets of feed links out of the logs.

The secret of a feed is part of the URL path, so Home Assistant and aiohttp log
it with every request when debug or info logging is on. None of that passes
through this integration's own log calls, so the only way to keep it out of
`home-assistant.log` is to scrub the records on their way out, like the
Telegram bot integration does for its tokens.
"""

from __future__ import annotations

import logging
from typing import override

from homeassistant.core import callback

REDACTED = "**REDACTED**"


class SecretRedactingFilter(logging.Filter):
    """Replace known feed secrets in log records with a placeholder."""

    def __init__(self) -> None:
        """Initialize the filter with no secrets to redact."""
        super().__init__()
        # Replaced rather than mutated, so the logging thread always reads a
        # consistent snapshot.
        self._secrets: frozenset[str] = frozenset()

    def add_secret(self, secret: str) -> None:
        """Start redacting a secret."""
        self._secrets |= {secret}

    def remove_secret(self, secret: str) -> None:
        """Stop redacting a secret."""
        self._secrets -= {secret}

    @override
    def filter(self, record: logging.LogRecord) -> bool:
        """Redact any known secret in the message and the traceback."""
        if not (secrets := self._secrets):
            return True

        message = record.getMessage()
        if any(secret in message for secret in secrets):
            for secret in secrets:
                message = message.replace(secret, REDACTED)
            record.msg = message
            record.args = None

        if record.exc_info:
            traceback = logging.Formatter().formatException(record.exc_info)
            if any(secret in traceback for secret in secrets):
                for secret in secrets:
                    traceback = traceback.replace(secret, REDACTED)
                # Hand the handler finished text so it cannot re-expand the
                # original exception.
                record.exc_text = traceback
                record.exc_info = None

        return True


_FILTER = SecretRedactingFilter()


@callback
def async_redact_secret(secret: str) -> None:
    """Redact the secret of a feed from every log record from now on."""
    # The filter goes on the root handlers, not on a logger: a logger's filters
    # only see records logged through that logger, and the secret is logged by
    # `homeassistant.helpers.http` and `aiohttp.access`. Handler filters see
    # every record that reaches them.
    for handler in logging.getLogger().handlers:
        if _FILTER not in handler.filters:
            handler.addFilter(_FILTER)

    _FILTER.add_secret(secret)


@callback
def async_unredact_secret(secret: str) -> None:
    """Stop redacting a secret that no longer opens a feed."""
    _FILTER.remove_secret(secret)
