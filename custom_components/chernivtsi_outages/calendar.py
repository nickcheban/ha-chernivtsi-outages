"""Calendar of scheduled outages."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import STATE_MAYBE, ChernivtsiOutagesConfigEntry
from .entity import ChernivtsiOutagesEntity
from .parser import Window

_SUMMARY = {
    "off": "Відключення",
    STATE_MAYBE: "Можливо заживлені",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChernivtsiOutagesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the calendar."""
    async_add_entities([OutageCalendar(entry.runtime_data, "outages")])


class OutageCalendar(ChernivtsiOutagesEntity, CalendarEntity):
    """Off and "maybe" windows as calendar events."""

    def _event(self, win: Window) -> CalendarEvent:
        return CalendarEvent(
            start=win.start,
            end=win.end,
            summary=_SUMMARY.get(win.kind, win.kind),
            description=f"Група {self.coordinator.group}",
            uid=f"{self.unique_id}_{win.start.isoformat()}_{win.kind}",
        )

    @property
    def event(self) -> CalendarEvent | None:
        now = self.coordinator.now()
        for win in self.coordinator.windows():
            if win.end > now:
                return self._event(win)
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [
            self._event(win)
            for win in self.coordinator.windows()
            if win.end > start_date and win.start < end_date
        ]
