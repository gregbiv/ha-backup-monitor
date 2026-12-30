"""Checks that look at files."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import time, timedelta
import os
from time import time as now_timestamp
from typing import Any

import probatio

from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import TextSelector

from ..status import CannotCheck, Report
from .base import Check

CONF_PATH = "path"
CONF_TARGET = "target"


def files(folder: str) -> Iterator[tuple[str, os.stat_result]]:
    """Yield relative path and stat of every visible file below a folder."""

    def fail(err: OSError) -> None:
        raise CannotCheck(f"{err.filename} cannot be read") from err

    if not os.path.isdir(folder):
        raise CannotCheck(f"{folder} not found")
    for root, dirs, names in os.walk(folder, onerror=fail):
        dirs[:] = [name for name in dirs if not name.startswith(".")]
        for name in names:
            if name.startswith(".") or name == "Thumbs.db":
                continue
            path = os.path.join(root, name)
            try:
                yield os.path.relpath(path, folder), os.lstat(path)
            except FileNotFoundError:
                continue  # deleted while we were looking


def path_error(hass: HomeAssistant, path: str) -> str | None:
    """Return what is wrong with a folder, if anything."""
    if not hass.config.is_allowed_path(path):
        return "not_allowed"
    try:
        next(files(path), None)
    except CannotCheck:
        return "cannot_read"
    return None


class NewestFile(Check):
    """A folder that should keep receiving files, such as photos from a phone."""

    max_age = timedelta(days=14)
    interval = timedelta(hours=1)
    overdue = "no new files for {age}"

    @staticmethod
    def fields() -> dict[Any, Any]:
        """Return the form fields."""
        return {probatio.Required(CONF_PATH): TextSelector()}

    @classmethod
    async def validate(
        cls, hass: HomeAssistant, config: dict[str, Any]
    ) -> dict[str, str]:
        """Try to read every folder, so typos show up right away."""
        errors = {}
        for key in (CONF_PATH, CONF_TARGET):
            if key in config and (
                error := await hass.async_add_executor_job(
                    path_error, hass, config[key]
                )
            ):
                errors[key] = error
        return errors

    async def poll(self) -> Report:
        """Return when the newest file arrived."""
        return await self.hass.async_add_executor_job(self._look)

    def _look(self) -> Report:
        # ctime is when a file arrived here, mtime is when a photo was taken.
        newest = max(
            (stat.st_ctime for _, stat in files(self.config[CONF_PATH])), default=None
        )
        return Report(last_success=newest)


class FolderCopy(NewestFile):
    """A folder that is copied to another one. Compares names and sizes."""

    max_age = timedelta(days=9)
    # Reads every file entry on both disks and wakes them if they sleep. Many servers
    # do their own daily jobs at midnight, so the disks are often awake just after it.
    at = time(0, 5)
    interval = timedelta(hours=1)
    overdue = "{message} for {age}"

    @staticmethod
    def fields() -> dict[Any, Any]:
        """Return the form fields."""
        return {
            probatio.Required(CONF_PATH): TextSelector(),
            probatio.Required(CONF_TARGET): TextSelector(),
        }

    def _look(self) -> Report:
        """Return until when everything was copied."""
        now = now_timestamp()
        copied = {path: stat.st_size for path, stat in files(self.config[CONF_TARGET])}
        # Remember when each file was first missing: the files in a renamed folder
        # keep their old dates.
        known, missing, empty = self.memory.get("missing", {}), {}, True
        for path, stat in files(self.config[CONF_PATH]):
            empty = False
            if copied.get(path) != stat.st_size:
                missing[path] = known.get(path, now)
        if empty:
            raise CannotCheck(f"{self.config[CONF_PATH]} is empty")
        self.memory["missing"] = missing
        count = len(missing)
        return Report(
            last_success=min(missing.values(), default=now),
            message=f"{count} file{'' if count == 1 else 's'} not copied",
        )
