"""Sensor that shows when calendar apps last requested a feed."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import RestoreSensor, SensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, signal_feed_requested
from .models import ICalFeedConfigEntry

# The sensor is updated by requests, never polled.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ICalFeedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensor of a feed."""
    async_add_entities([LastRequestSensor(entry)])


class LastRequestSensor(RestoreSensor):
    """When a calendar app last requested the feed.

    Lets automations notice that a calendar app stopped syncing.
    """

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "last_request"

    def __init__(self, entry: ICalFeedConfigEntry) -> None:
        """Describe the sensor of a feed."""
        self._entry_id = entry.entry_id
        self._attr_unique_id = f"{entry.entry_id}_last_request"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Restore the last request and listen for new ones."""
        await super().async_added_to_hass()
        # Without this, the sensor is unknown after every restart.
        if (last := await self.async_get_last_sensor_data()) and isinstance(
            last.native_value, datetime
        ):
            self._attr_native_value = last.native_value
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, signal_feed_requested(self._entry_id), self._requested
            )
        )

    @callback
    def _requested(self, moment: datetime) -> None:
        """Show a new request."""
        self._attr_native_value = moment
        self.async_write_ha_state()
