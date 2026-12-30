"""What every check has in common. Read this to add your own."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import time, timedelta
from typing import Any, ClassVar

from homeassistant.core import CALLBACK_TYPE, HomeAssistant

from ..status import Report

type Push = Callable[[Report], None]


class Check(ABC):
    """One way to find out when a backup last worked.

    Implement `poll` for something you look at, `start` for something that tells you,
    or both. Add the class to CHECKS and its texts to translations/en.json.
    """

    # Warn after this long without a backup, unless the user changes it.
    max_age: ClassVar[timedelta] = timedelta(days=9)
    # How often to call poll. None if there is nothing to poll.
    interval: ClassVar[timedelta | None] = timedelta(minutes=5)
    # Look only once a day, at this local time. Then `interval` is how long to wait
    # before trying again if the source could not be read.
    at: ClassVar[time | None] = None
    # The reason shown when the backup is overdue. {age} and {message} are filled in.
    overdue: ClassVar[str] = "no backup for {age}"

    def __init__(
        self, hass: HomeAssistant, config: dict[str, Any], memory: dict[str, Any]
    ) -> None:
        """Initialize. Whatever is put into `memory` survives restarts."""
        self.hass = hass
        self.config = config
        self.memory = memory

    @staticmethod
    @abstractmethod
    def fields() -> dict[Any, Any]:
        """Return the form fields of this check."""

    @classmethod
    async def validate(
        cls, hass: HomeAssistant, config: dict[str, Any]
    ) -> dict[str, str]:
        """Return an error for every field that cannot work."""
        return {}

    @classmethod
    def hint(cls, hass: HomeAssistant, config: dict[str, Any]) -> str | None:
        """Return something the user has to know after adding this backup."""
        return None

    async def poll(self) -> Report:
        """Look at the backup. Raise CannotCheck if that does not work."""
        raise NotImplementedError

    async def start(self, push: Push) -> CALLBACK_TYPE | None:
        """Start listening, and return how to stop."""
        return None
