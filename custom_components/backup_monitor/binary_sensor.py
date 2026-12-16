"""Whether something is wrong with the backup."""

from __future__ import annotations

from typing import Any, override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import BackupConfigEntry, BackupCoordinator
from .entity import BackupEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BackupConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensor."""
    async_add_entities([BackupProblemSensor(entry.runtime_data)])


class BackupProblemSensor(BackupEntity, BinarySensorEntity):
    """On when the backup failed, is too old or cannot be checked."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: BackupCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "problem")

    @property
    @override
    def is_on(self) -> bool:
        """Return whether there is a problem."""
        return self.coordinator.data.verdict.reason is not None

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the reason, and when the problem began."""
        verdict = self.coordinator.data.verdict
        return {
            "reason": verdict.reason,
            "since": verdict.since and dt_util.utc_from_timestamp(verdict.since),
        }
