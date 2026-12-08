"""Binary sensor: is power scheduled right now."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ChernivtsiOutagesConfigEntry
from .entity import ChernivtsiOutagesEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChernivtsiOutagesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensor."""
    async_add_entities([PowerScheduledBinarySensor(entry.runtime_data, "power")])


class PowerScheduledBinarySensor(ChernivtsiOutagesEntity, BinarySensorEntity):
    """On when the group has power according to the schedule."""

    _attr_device_class = BinarySensorDeviceClass.POWER

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.power_now()
