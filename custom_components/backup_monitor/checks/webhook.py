"""Backups that send a signal. Works from any machine that can reach Home Assistant."""

from __future__ import annotations

from http import HTTPStatus
import time
from typing import Any

from aiohttp import web
import probatio

from homeassistant.components import webhook
from homeassistant.const import CONF_WEBHOOK_ID
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers.network import NoURLAvailableError
from homeassistant.helpers.selector import BooleanSelector

from ..const import DOMAIN
from ..status import CannotCheck, Report, Result
from .base import Check, Push
from .report import MAX_SIZE, parse

CONF_LOCAL_ONLY = "local_only"


class Webhook(Check):
    """The backup program calls an address when it is done."""

    interval = None

    @staticmethod
    def fields() -> dict[Any, Any]:
        """Return the form fields."""
        return {probatio.Required(CONF_LOCAL_ONLY, default=True): BooleanSelector()}

    @classmethod
    def hint(cls, hass: HomeAssistant, config: dict[str, Any]) -> str:
        """Return the address, which is also the password."""
        webhook_id = config.setdefault(CONF_WEBHOOK_ID, webhook.async_generate_id())
        try:
            return webhook.async_generate_url(hass, webhook_id)
        except NoURLAvailableError:
            return webhook.async_generate_path(webhook_id)

    async def start(self, push: Push) -> CALLBACK_TYPE:
        """Listen for signals."""
        webhook_id = self.config[CONF_WEBHOOK_ID]

        async def signal(
            hass: HomeAssistant, webhook_id: str, request: web.Request
        ) -> web.Response:
            try:
                body = await request.content.read(MAX_SIZE)
                report = parse(body) if body.strip() else Report(result=Result.OK)
                if report.result is None:
                    raise CannotCheck("the report has no result")
                if report.result is Result.OK and report.last_success is None:
                    report = Report(
                        last_success=time.time(),
                        result=report.result,
                        message=report.message,
                    )
                push(report)
            except CannotCheck as err:
                return web.Response(status=HTTPStatus.BAD_REQUEST, text=str(err))
            return web.Response()

        webhook.async_register(
            self.hass,
            DOMAIN,
            "Backup Monitor",
            webhook_id,
            signal,
            local_only=self.config[CONF_LOCAL_ONLY],
            allowed_methods=["POST"],
        )
        return lambda: webhook.async_unregister(self.hass, webhook_id)
