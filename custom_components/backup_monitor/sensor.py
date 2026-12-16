"""When the last backup was, and how it is doing."""

from __future__ import annotations

from datetime import datetime
from typing import override

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import BackupConfigEntry, BackupCoordinator
from .entity import BackupEntity
from .status import Status


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BackupConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(
        [LastBackupSensor(entry.runtime_data), StatusSensor(entry.runtime_data)]
    )


class LastBackupSensor(BackupEntity, SensorEntity):
    """Time of the last good backup."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: BackupCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "last_backup")

    @property
    @override
    def native_value(self) -> datetime | None:
        """Return the time."""
        last = self.coordinator.data.last_success
        return dt_util.utc_from_timestamp(last) if last else None


class StatusSensor(BackupEntity, SensorEntity):
    """The status in one word."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, coordinator: BackupCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "status")
        self._attr_options = [status.value for status in Status]

    @property
    @override
    def native_value(self) -> str:
        """Return the status."""
        return self.coordinator.data.verdict.status.value
