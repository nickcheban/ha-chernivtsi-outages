"""Diagnostics: parsed schedule cache (no personal data is involved)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import ChernivtsiOutagesConfigEntry
from .parser import slots_to_string


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ChernivtsiOutagesConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    c = entry.runtime_data
    data = c.data
    return {
        "group": c.group,
        "options": dict(entry.options),
        "last_update_success": c.last_update_success,
        "fetched_at": data.fetched_at.isoformat() if data and data.fetched_at else None,
        "last_change": data.last_change.isoformat()
        if data and data.last_change
        else None,
        "days": {
            day.isoformat(): {
                "as_of": sched.as_of,
                "groups_found": sorted(sched.groups),
                "slots": slots_to_string(sched.slots(c.group)),
            }
            for day, sched in (data.days.items() if data else [])
        },
    }
