"""Runs the check of one backup and keeps what is known about it."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import logging
from typing import Any, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .checks import CHECKS
from .const import CONF_MAX_AGE, CONF_TYPE, DOMAIN
from .status import CannotCheck, Facts, Report, Verdict, judge

_LOGGER = logging.getLogger(__name__)

# The age is judged this often, even for backups that send a signal.
UPDATE_INTERVAL = timedelta(minutes=5)
# Reading two large folders can take a while, but not this long.
STUCK_AFTER = 3600

type BackupConfigEntry = ConfigEntry[BackupCoordinator]


@dataclass(frozen=True)
class BackupState:
    """What the entities show."""

    verdict: Verdict
    last_success: float | None


def store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the storage that survives restarts."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


class BackupCoordinator(DataUpdateCoordinator[BackupState]):
    """Watch one backup."""

    config_entry: BackupConfigEntry

    def __init__(self, hass: HomeAssistant, entry: BackupConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            name=entry.title,
            config_entry=entry,
            update_interval=UPDATE_INTERVAL,
        )
        self._config = {k: v for k, v in entry.data.items() if k != CONF_MAX_AGE}
        self._max_age = timedelta(**entry.data[CONF_MAX_AGE]).total_seconds()
        self._store = store(hass, entry.entry_id)
        self._facts = Facts(added=self._now())
        self._memory: dict[str, Any] = {}
        self._saved: dict[str, Any] = {}
        self._polled = 0.0
        self._judged = self._now()

    @staticmethod
    def _now() -> float:
        return dt_util.utcnow().timestamp()

    async def async_start(self) -> None:
        """Continue with what was known before the restart."""
        saved = await self._store.async_load()
        # What was known about another folder says nothing about this one.
        if saved and saved["config"] == self._config:
            self._facts, self._memory = Facts(**saved["facts"]), saved["memory"]
            self._polled = saved.get("polled", 0.0)
        self.check = CHECKS[self._config[CONF_TYPE]](
            self.hass, self._config, self._memory
        )
        self.data = self._judge()
        await self._async_save()
        if stop := await self.check.start(self._push):
            self.config_entry.async_on_unload(stop)

    @property
    def healthy(self) -> bool:
        """Whether the monitoring works, no matter how the backup is."""
        return not self._facts.error and self._now() - self._judged < STUCK_AFTER

    def _judge(self) -> BackupState:
        self._judged = self._now()
        return BackupState(
            judge(self._facts, self._judged, self._max_age, self.check.overdue),
            self._facts.last_success,
        )

    def _snapshot(self) -> dict[str, Any]:
        snapshot = {
            "config": self._config,
            "facts": asdict(self._facts),
            "memory": dict(self._memory),
        }
        # So that a restart does not wake the disks. The others look often anyway.
        if self.check.at:
            snapshot["polled"] = self._polled
        return snapshot

    def _due(self) -> bool:
        """Return whether it is time to look."""
        if not self.check.interval:
            return False
        # Timers are not exact, so half an interval of slack decides nothing wrong.
        waited = self._now() - self._polled >= (
            self.check.interval.total_seconds() - UPDATE_INTERVAL.total_seconds() / 2
        )
        if not self.check.at:
            return waited
        now = dt_util.now()
        last = datetime.combine(now.date(), self.check.at, now.tzinfo)
        if last > now:
            last = datetime.combine(
                now.date() - timedelta(days=1), self.check.at, now.tzinfo
            )
        return self._polled < last.timestamp() or bool(self._facts.error and waited)

    async def _async_save(self) -> None:
        if (snapshot := self._snapshot()) != self._saved:
            self._saved = snapshot
            await self._store.async_save(snapshot)

    @callback
    def _push(self, report: Report) -> None:
        """Take a report that arrived by itself. Raises CannotCheck if it is nonsense."""
        self._facts.apply(report, self._now())
        self.async_set_updated_data(self._judge())
        self.config_entry.async_create_task(
            self.hass, self._async_save(), "backup_monitor save"
        )

    @override
    async def _async_update_data(self) -> BackupState:
        if self._due():
            try:
                report = await self.check.poll()
                self._facts.apply(report, self._now())
            except CannotCheck as err:
                self._facts.unreadable(str(err), self._now())
            except Exception:  # a broken check must not go quiet
                _LOGGER.exception("Checking %s failed", self.name)
                self._facts.unreadable("see the log", self._now())
            self._polled = self._now()
            await self._async_save()
        return self._judge()
