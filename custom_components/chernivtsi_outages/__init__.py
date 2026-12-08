"""Chernivtsi Outages: hourly outage schedule of Chernivtsioblenergo."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import TIMEZONE
from .coordinator import ChernivtsiOutagesConfigEntry, ChernivtsiOutagesCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.SENSOR,
]


async def async_setup_entry(
    hass: HomeAssistant, entry: ChernivtsiOutagesConfigEntry
) -> bool:
    """Set up one schedule group."""
    tz = await dt_util.async_get_time_zone(TIMEZONE)
    coordinator = ChernivtsiOutagesCoordinator(hass, entry, tz)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _slot_boundary(_now) -> None:
        # States change at :00 and :30 even when the page did not.
        coordinator.async_update_listeners()

    entry.async_on_unload(
        async_track_time_change(hass, _slot_boundary, minute=(0, 30), second=1)
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: ChernivtsiOutagesConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
