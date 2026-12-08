"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN, MANUFACTURER
from .coordinator import ChernivtsiOutagesCoordinator


class ChernivtsiOutagesEntity(CoordinatorEntity[ChernivtsiOutagesCoordinator]):
    """Common device and naming for all entities of a group."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: ChernivtsiOutagesCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name=f"Відключення: група {coordinator.group}",
            manufacturer=MANUFACTURER,
            model="Графік погодинних відключень",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://oblenergo.cv.ua/shutdowns/",
        )

    @property
    def available(self) -> bool:
        """Stay available on the cached schedule while the site is briefly down.

        The schedule is known in advance, so a failed poll does not make it
        wrong. Check ``last_update_success`` on the "last change" sensor.
        """
        return self.coordinator.data is not None
