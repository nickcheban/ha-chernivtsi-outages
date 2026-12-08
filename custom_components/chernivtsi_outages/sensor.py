"""Sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import (
    STATE_MAYBE,
    STATE_OFF,
    STATE_ON,
    ChernivtsiOutagesConfigEntry,
    ChernivtsiOutagesCoordinator,
)
from .entity import ChernivtsiOutagesEntity
from .parser import slots_to_string


def _schedule_value(offset: int) -> Callable[[ChernivtsiOutagesCoordinator], Any]:
    return lambda c: slots_to_string(c.slots(offset))


def _schedule_attrs(offset: int) -> Callable[[ChernivtsiOutagesCoordinator], dict]:
    def attrs(c: ChernivtsiOutagesCoordinator) -> dict[str, Any]:
        sched = c.day_schedule(offset)
        slots = c.slots(offset)
        if sched is None or slots is None:
            return {"published": False}
        day = sched.day
        return {
            "published": True,
            "date": day.isoformat(),
            "as_of": sched.as_of,
            "slots": slots,
            "windows": [
                {
                    "start": w.start.isoformat(),
                    "end": w.end.isoformat(),
                    "kind": w.kind,
                }
                for w in c.windows()
                if w.start.date() == day
            ],
        }

    return attrs


def _outage_end(c: ChernivtsiOutagesCoordinator) -> datetime | None:
    win = c.current_or_next_outage()
    return win.end if win else None


@dataclass(frozen=True, kw_only=True)
class OutageSensorDescription(SensorEntityDescription):
    """Sensor description with value / attribute callbacks."""

    value_fn: Callable[[ChernivtsiOutagesCoordinator], Any]
    attrs_fn: Callable[[ChernivtsiOutagesCoordinator], dict[str, Any]] | None = None


SENSORS: tuple[OutageSensorDescription, ...] = (
    OutageSensorDescription(
        key="state_now",
        device_class=SensorDeviceClass.ENUM,
        options=[STATE_ON, STATE_OFF, STATE_MAYBE],
        value_fn=lambda c: c.state_now(),
    ),
    OutageSensorDescription(
        key="next_outage_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: c.next_outage_start(),
    ),
    OutageSensorDescription(
        key="outage_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_outage_end,
    ),
    OutageSensorDescription(
        key="off_hours_today",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        value_fn=lambda c: c.off_hours(0),
    ),
    OutageSensorDescription(
        key="off_hours_tomorrow",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        value_fn=lambda c: c.off_hours(1),
    ),
    OutageSensorDescription(
        key="schedule_today",
        value_fn=_schedule_value(0),
        attrs_fn=_schedule_attrs(0),
    ),
    OutageSensorDescription(
        key="schedule_tomorrow",
        value_fn=_schedule_value(1),
        attrs_fn=_schedule_attrs(1),
    ),
    OutageSensorDescription(
        key="last_change",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.data.last_change if c.data else None,
        attrs_fn=lambda c: {
            "fingerprint": c.fingerprint(),
            "last_update_success": c.last_update_success,
            "fetched_at": c.data.fetched_at.isoformat()
            if c.data and c.data.fetched_at
            else None,
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChernivtsiOutagesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add sensors."""
    coordinator = entry.runtime_data
    async_add_entities(OutageSensor(coordinator, desc) for desc in SENSORS)


class OutageSensor(ChernivtsiOutagesEntity, SensorEntity):
    """Schedule-derived sensor."""

    entity_description: OutageSensorDescription

    def __init__(
        self,
        coordinator: ChernivtsiOutagesCoordinator,
        description: OutageSensorDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator)
