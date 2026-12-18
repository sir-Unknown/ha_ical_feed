"""Remember the secrets of replaced and deleted feeds."""

from __future__ import annotations

import hashlib
from typing import TypedDict

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

DATA_RETIRED_SECRETS: HassKey[RetiredSecrets] = HassKey(f"{DOMAIN}_retired_secrets")

# Old links stay recognizable for this many replaced or deleted feeds.
MAX_RETIRED = 100
_SAVE_DELAY = 1


class _StoreData(TypedDict):
    secrets: list[str]


class RetiredSecrets:
    """Hashes of secrets that no longer belong to a feed.

    Calendar apps keep polling an old link. Recognizing it gives them a
    `410 Gone` instead of counting their requests as guesses.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Set up the storage."""
        self._store = Store[_StoreData](hass, 1, f"{DOMAIN}.retired_secrets")
        self._hashes: list[str] = []

    async def async_load(self) -> None:
        """Load the secrets from storage."""
        if data := await self._store.async_load():
            self._hashes = data["secrets"]

    def __contains__(self, secret: str) -> bool:
        """Return whether a secret belonged to a feed."""
        return _hash(secret) in self._hashes

    @callback
    def async_retire(self, secret: str) -> None:
        """Remember a secret that no longer belongs to a feed."""
        self._hashes = [*self._hashes, _hash(secret)][-MAX_RETIRED:]
        self._store.async_delay_save(lambda: {"secrets": self._hashes}, _SAVE_DELAY)


def _hash(secret: str) -> str:
    """Hash a secret, so the storage holds no working links."""
    return hashlib.sha256(secret.encode()).hexdigest()
