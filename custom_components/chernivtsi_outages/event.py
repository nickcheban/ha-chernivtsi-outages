"""Event entity: the schedule changed or tomorrow got published."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import EVENT_SCHEDULE_CHANGED, EVENT_TOMORROW_PUBLISHED
from .coordinator import ChernivtsiOutagesConfigEntry
from .entity import ChernivtsiOutagesEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChernivtsiOutagesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the event entity."""
    async_add_entities([ScheduleUpdateEvent(entry.runtime_data, "schedule_update")])


class ScheduleUpdateEvent(ChernivtsiOutagesEntity, EventEntity):
    """Fires when a new version of the schedule for this group appears."""

    _attr_event_types = [EVENT_SCHEDULE_CHANGED, EVENT_TOMORROW_PUBLISHED]

    @callback
    def _handle_coordinator_update(self) -> None:
        events = self.coordinator.pending_events
        self.coordinator.pending_events = []
        for event_type, payload in events:
            self._trigger_event(event_type, payload)
        super()._handle_coordinator_update()
