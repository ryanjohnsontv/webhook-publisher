"""Webhook Publisher: pings a service on entity state changes, routed by domain.

Each webhook mirrors what a live Home Assistant WebSocket subscription
delivers for a state_changed event: {"entity_id": ..., "old_state": ...,
"new_state": ...}, with old_state/new_state each the full state object
(state + attributes) via State.as_dict() — or null for a newly-created or
just-removed entity. Carrying both sides means the consumer never needs a
follow-up REST fetch (or its own memoized "last seen" value) just to detect
a transition or diff attributes.

Configured entirely through the UI (see config_flow.py) — there is no YAML
setup path.
"""

from __future__ import annotations

import logging

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant, State
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_BASE_URL, CONF_ENDPOINTS, CONF_EVENT_ENDPOINTS, CONF_TOKEN, endpoint_url
from .http import register_registry_view

_LOGGER = logging.getLogger(__name__)


async def _post_json(hass: HomeAssistant, url: str, token: str, payload: dict) -> None:
    session = async_get_clientsession(hass)
    # token is entirely optional (see config_flow.py) — sent as a Bearer
    # header when set, omitted otherwise. Whether the receiving service
    # validates it is up to that service; an empty token just means an
    # unauthenticated POST, the expected case on an internal network.
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=5)) as resp:
            if resp.status >= 400:
                _LOGGER.warning("webhook_publisher: POST %s failed: %s", url, resp.status)
    except aiohttp.ClientError as err:
        _LOGGER.warning("webhook_publisher: POST %s failed: %s", url, err)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up webhook_publisher from a config entry."""
    base_url: str = entry.data[CONF_BASE_URL]
    token: str = entry.data.get(CONF_TOKEN, "")
    endpoints: dict[str, str] = entry.data[CONF_ENDPOINTS]
    event_endpoints: dict[str, str] = entry.data.get(CONF_EVENT_ENDPOINTS, {})

    async def _handle_state_changed(event: Event) -> None:
        entity_id: str = event.data["entity_id"]
        domain = entity_id.partition(".")[0]
        path = endpoints.get(domain)
        if path is None:
            return

        old_state: State | None = event.data.get("old_state")
        new_state: State | None = event.data.get("new_state")
        # Both sides come straight from the event, not a later refetch —
        # some entities (e.g. scripts) pulse through a value too quickly
        # for a refetch to reliably observe it.
        payload = {
            "entity_id": entity_id,
            "old_state": old_state.as_dict() if old_state else None,
            "new_state": new_state.as_dict() if new_state else None,
        }
        hass.async_create_task(_post_json(hass, endpoint_url(base_url, path), token, payload))

    entry.async_on_unload(hass.bus.async_listen(EVENT_STATE_CHANGED, _handle_state_changed))

    for event_type, path in event_endpoints.items():
        url = endpoint_url(base_url, path)

        def _make_handler(url: str):
            async def _handle_event(event: Event) -> None:
                hass.async_create_task(_post_json(hass, url, token, dict(event.data)))

            return _handle_event

        entry.async_on_unload(hass.bus.async_listen(event_type, _make_handler(url)))

    register_registry_view(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry — the state-changed listener is torn down via
    entry.async_on_unload, registered in async_setup_entry, so there's
    nothing left to do here.
    """
    return True
