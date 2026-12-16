"""What both entities of a backup have in common."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_TYPE, DOMAIN
from .coordinator import BackupCoordinator


class BackupEntity(CoordinatorEntity[BackupCoordinator]):
    """An entity that belongs to one backup."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BackupCoordinator, key: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            model=entry.data[CONF_TYPE].replace("_", " ").capitalize(),
            entry_type=DeviceEntryType.SERVICE,
        )
