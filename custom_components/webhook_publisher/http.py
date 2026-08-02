"""Registry view for webhook_publisher.

Exposes a minimal, already-filtered slice of Home Assistant's device and
entity registries for whatever's consuming webhook_publisher's pings —
Home Assistant's own REST API has no registry endpoint at all, only its
WebSocket API does, so this fills that specific gap. Protected by the same
long-lived token every other /api/* endpoint uses (HomeAssistantView
defaults to requires_auth = True) — no separate shared secret needed.

Not called by anything by default — kept available for a consumer that
wants a lightweight device/entity registry dump without needing its own
WebSocket connection to Home Assistant.
"""

from __future__ import annotations

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

REGISTRY_VIEW_URL = "/api/webhook_publisher/registry"
_DATA_VIEW_REGISTERED = "registry_view_registered"


class RegistryView(HomeAssistantView):
    """GET /api/webhook_publisher/registry — device + entity registry dump."""

    url = REGISTRY_VIEW_URL
    name = "api:webhook_publisher:registry"

    async def get(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app["hass"]

        devices = [
            {"id": device.id, "manufacturer": device.manufacturer, "model": device.model}
            for device in dr.async_get(hass).devices.values()
        ]
        entities = [
            {"entity_id": entity.entity_id, "device_id": entity.device_id, "platform": entity.platform}
            for entity in er.async_get(hass).entities.values()
        ]
        return self.json({"devices": devices, "entities": entities})


def register_registry_view(hass: HomeAssistant) -> None:
    """Register RegistryView once per hass instance. async_setup_entry can
    run more than once across an integration reload (and once per config
    entry, since multiple entries are supported — see config_flow.py), and
    HomeAssistantView registration isn't idempotent on its own. Tracked in
    hass.data rather than a module-level global so it stays scoped to this
    hass instance instead of leaking across, e.g., separate test runs.
    """
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get(_DATA_VIEW_REGISTERED):
        return
    hass.http.register_view(RegistryView())
    domain_data[_DATA_VIEW_REGISTERED] = True
