"""Add and change backups in the app."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.helpers.selector import (
    DurationSelector,
    DurationSelectorConfig,
    TextSelector,
)

from .checks import CHECKS
from .const import CONF_MAX_AGE, CONF_TYPE, DOMAIN


def _schema(kind: str) -> probatio.Schema:
    check = CHECKS[kind]
    return probatio.Schema(
        {
            probatio.Required(CONF_NAME): TextSelector(),
            **check.fields(),
            probatio.Required(
                CONF_MAX_AGE,
                default={"days": check.max_age.days, "hours": 0, "minutes": 0},
            ): DurationSelector(DurationSelectorConfig(enable_day=True)),
        }
    )


class BackupMonitorConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry for each backup."""

    _title: str
    _data: dict[str, Any]

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose how the backup is checked."""
        return self.async_show_menu(step_id="user", menu_options=list(CHECKS))

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change an existing backup."""
        entry = self._get_reconfigure_entry()
        kind = entry.data[CONF_TYPE]
        errors: dict[str, str] = {}
        if user_input is not None and not (
            errors := await self._read(kind, user_input)
        ):
            if secret := entry.data.get("webhook_id"):
                self._data["webhook_id"] = secret
            return self.async_update_reload_and_abort(
                entry, title=self._title, data=self._data
            )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _schema(kind), user_input or {CONF_NAME: entry.title, **entry.data}
            ),
            errors=errors,
            description_placeholders={
                "hint": CHECKS[kind].hint(self.hass, dict(entry.data)) or ""
            },
        )

    async def async_step_hint(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show what the user has to do, such as calling an address."""
        hint = CHECKS[self._data[CONF_TYPE]].hint(self.hass, self._data)
        if user_input is None and hint:
            return self.async_show_form(
                step_id="hint", description_placeholders={"hint": hint}
            )
        return self.async_create_entry(title=self._title, data=self._data)

    async def _read(self, kind: str, user_input: dict[str, Any]) -> dict[str, str]:
        """Take over the form, and return what is wrong with it."""
        self._data = {CONF_TYPE: kind, **user_input}
        self._title = self._data.pop(CONF_NAME)
        if timedelta(**self._data[CONF_MAX_AGE]) < timedelta(minutes=5):
            return {CONF_MAX_AGE: "too_short"}
        return await CHECKS[kind].validate(self.hass, self._data)

    async def _add(
        self, kind: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None and not (
            errors := await self._read(kind, user_input)
        ):
            if kind != "webhook":  # every signal has its own address
                self._async_abort_entries_match(
                    {k: v for k, v in self._data.items() if k != CONF_MAX_AGE}
                )
            return await self.async_step_hint()
        return self.async_show_form(
            step_id=kind,
            data_schema=self.add_suggested_values_to_schema(_schema(kind), user_input),
            errors=errors,
        )


def _step(kind: str) -> Callable:
    async def step(
        self: BackupMonitorConfigFlow, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._add(kind, user_input)

    return step


# Every check gets its own form without touching this file.
for _kind in CHECKS:
    setattr(BackupMonitorConfigFlow, f"async_step_{_kind}", _step(_kind))
