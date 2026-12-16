"""Reports that a backup program writes or sends as JSON."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import probatio

from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import TextSelector

from ..status import CannotCheck, Report, Result
from .base import Check
from .files import CONF_PATH

MAX_SIZE = 10_000


def parse(text: str | bytes) -> Report:
    """Read {"result": "ok", "last_success": 1797451026, "message": "..."}."""
    try:
        data = json.loads(text)
        last = float(data.get("last_success") or 0)
        result = Result(data["result"]) if "result" in data else None
    except (ValueError, TypeError, AttributeError) as err:
        raise CannotCheck("the report is not valid") from err
    if not math.isfinite(last):
        raise CannotCheck("the report is not valid")
    return Report(
        last_success=last or None,
        result=result,
        message=str(data.get("message") or "")[:200],
    )


def read(path: str) -> Report:
    """Read a status file."""
    try:
        with Path(path).open("rb") as file:
            return parse(file.read(MAX_SIZE))
    except OSError as err:
        raise CannotCheck(f"{path} cannot be read") from err


class StatusFile(Check):
    """A small file that the backup program writes after every run."""

    @staticmethod
    def fields() -> dict[Any, Any]:
        """Return the form fields."""
        return {probatio.Required(CONF_PATH): TextSelector()}

    @classmethod
    async def validate(
        cls, hass: HomeAssistant, config: dict[str, Any]
    ) -> dict[str, str]:
        """Try to read the file."""

        def error() -> str | None:
            if not hass.config.is_allowed_path(config[CONF_PATH]):
                return "not_allowed"
            try:
                read(config[CONF_PATH])
            except CannotCheck:
                return "cannot_read"
            return None

        found = await hass.async_add_executor_job(error)
        return {CONF_PATH: found} if found else {}

    async def poll(self) -> Report:
        """Read the file."""
        return await self.hass.async_add_executor_job(read, self.config[CONF_PATH])
