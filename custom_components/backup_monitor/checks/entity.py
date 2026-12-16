"""Backups that Home Assistant already knows about through another integration."""

from __future__ import annotations

from typing import Any

import probatio

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.selector import (
    EntityFilterSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
)
from homeassistant.util import dt as dt_util

from ..status import CannotCheck, Report, Result
from .base import Check, Push

CONF_ENTITY = "entity"
CONF_FAILED = "failed_entity"


class ExistingEntity(Check):
    """An entity whose state is the time of the last backup."""

    @staticmethod
    def fields() -> dict[Any, Any]:
        """Return the form fields."""
        return {
            probatio.Required(CONF_ENTITY): EntitySelector(
                EntitySelectorConfig(
                    filter=[
                        EntityFilterSelectorConfig(
                            domain="sensor", device_class="timestamp"
                        ),
                        EntityFilterSelectorConfig(domain=["event", "input_datetime"]),
                    ]
                )
            ),
            probatio.Optional(CONF_FAILED): EntitySelector(
                EntitySelectorConfig(domain="binary_sensor")
            ),
        }

    @classmethod
    async def validate(
        cls, hass: HomeAssistant, config: dict[str, Any]
    ) -> dict[str, str]:
        """Check that the state is a time."""
        try:
            cls(hass, config, {}).read()
        except CannotCheck:
            return {CONF_ENTITY: "not_a_time"}
        return {}

    def read(self) -> Report:
        """Return what the entities say."""
        entity = self.config[CONF_ENTITY]
        state = self.hass.states.get(entity)
        if state is None or state.state == STATE_UNAVAILABLE:
            raise CannotCheck(f"{entity} is not available")
        last = None
        if state.state != STATE_UNKNOWN:
            if (when := dt_util.parse_datetime(state.state)) is None:
                raise CannotCheck(f"{entity} is not a time")
            last = dt_util.as_utc(when).timestamp()
        result = None
        if failed := self.config.get(CONF_FAILED):
            if (state := self.hass.states.get(failed)) is None or state.state in (
                STATE_UNAVAILABLE,
                STATE_UNKNOWN,
            ):
                raise CannotCheck(f"{failed} is not available")
            result = Result.FAILED if state.state == STATE_ON else Result.OK
        return Report(last_success=last, result=result)

    async def poll(self) -> Report:
        """Read the entities now and then, in case one disappears."""
        return self.read()

    async def start(self, push: Push) -> CALLBACK_TYPE:
        """React to every change."""

        @callback
        def changed(_: Any) -> None:
            try:
                push(self.read())
            except CannotCheck:
                pass  # poll reports it if it stays that way

        watched = [self.config[CONF_ENTITY]]
        if failed := self.config.get(CONF_FAILED):
            watched.append(failed)
        return async_track_state_change_event(self.hass, watched, changed)
