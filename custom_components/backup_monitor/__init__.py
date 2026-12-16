"""Backup Monitor: tells you when a backup is too old."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import BackupConfigEntry, BackupCoordinator, store
from .health import HealthView

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the health address once."""
    hass.http.register_view(HealthView)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BackupConfigEntry) -> bool:
    """Start watching one backup."""
    entry.runtime_data = coordinator = BackupCoordinator(hass, entry)
    await coordinator.async_start()
    # Keep watching even if somebody disables the entities.
    entry.async_on_unload(coordinator.async_add_listener(lambda: None))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # The first look can take minutes in a large folder, so nothing waits for it.
    entry.async_create_background_task(
        hass, coordinator.async_refresh(), "backup_monitor first check"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BackupConfigEntry) -> bool:
    """Stop watching."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: BackupConfigEntry) -> None:
    """Forget what was known about this backup."""
    await store(hass, entry.entry_id).async_remove()
