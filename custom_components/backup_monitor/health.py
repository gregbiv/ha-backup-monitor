"""An address for another machine to check that the monitor itself still works."""

from __future__ import annotations

from http import HTTPStatus

from aiohttp import web

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from .const import DOMAIN


class HealthView(HomeAssistantView):
    """Answer 200 while every backup is being checked, otherwise 503.

    It needs no login, so it says nothing else. An old backup is not an error here.
    """

    url = f"/api/{DOMAIN}/health"
    name = f"api:{DOMAIN}:health"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        """Report whether the monitor works."""
        entries = request.app[KEY_HASS].config_entries.async_entries(
            DOMAIN, include_disabled=False
        )
        healthy = bool(entries) and all(
            entry.state is ConfigEntryState.LOADED and entry.runtime_data.healthy
            for entry in entries
        )
        return self.json(
            {"status": "ok" if healthy else "error"},
            HTTPStatus.OK if healthy else HTTPStatus.SERVICE_UNAVAILABLE,
        )
