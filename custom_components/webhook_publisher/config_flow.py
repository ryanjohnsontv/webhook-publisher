"""Config flow for the webhook_publisher integration.

Two steps: the first collects the receiving service's address (ip:port,
whatever language it's written in) plus which domains and/or raw events
should be forwarded (a checklist for each); the second — built dynamically
from that answer — asks for just the path each selected domain/event
should be posted to, prefixed in the UI with the base URL so it's clear
what the full request URL will be. One base URL per config entry: if a
domain/event needs to go somewhere else entirely, add a second entry for
it (see WebhookPublisherConfigFlow's async_step_user for why multiple
entries are safe to have).

Both checklists are built fresh on each load by scanning hass directly,
never from a fixed list: the domain checklist from every domain that
actually has an entity right now (see _in_use_domains), and the events
checklist from every event type with an active listener anywhere in hass
(see _in_use_events) — a running Home Assistant instance always has some
of both. Picking one your receiving service doesn't handle is harmless, so
there's no need to restrict either list to what's currently wired. Nothing
is pre-checked in either checklist.

Both steps double as the reconfigure flow (see async_step_reconfigure):
the same two forms are shown pre-filled with the entry's current values
(via add_suggested_values_to_schema) instead of empty ones, and submitting
updates the existing entry in place — see WebhookPublisherConfigFlow's
_finish for the branch between the two.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigFlow
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import selector

from .const import (
    CONF_BASE_URL,
    CONF_DOMAINS,
    CONF_ENDPOINTS,
    CONF_EVENT_ENDPOINTS,
    CONF_EVENTS,
    CONF_TOKEN,
    DOMAIN,
)

# Event fields on the dynamically-built "endpoints" step schema are
# prefixed to guarantee they can never collide with a domain field key —
# domain names never contain a colon, so this is collision-free regardless
# of which domains happen to be in use.
_EVENT_FIELD_PREFIX = "event:"


def _in_use_domains(hass: HomeAssistant) -> list[str]:
    """Every domain with at least one entity in hass right now, sorted."""
    return sorted({state.domain for state in hass.states.async_all()})


def _in_use_events(hass: HomeAssistant) -> list[str]:
    """Every event type with an active listener anywhere in hass right
    now, sorted.
    """
    return sorted(str(event_type) for event_type in hass.bus.async_listeners())


def _user_data_schema(
    hass: HomeAssistant, extra_domains: list[str] | None = None, extra_events: list[str] | None = None
) -> vol.Schema:
    # extra_domains/extra_events are folded in so a domain/event already
    # configured on a reconfigure never disappears from the checklist just
    # because it's no longer "in use" right this second (e.g. its last
    # entity was removed) — reconfiguring should never silently drop
    # something that was already working.
    available_domains = sorted({*_in_use_domains(hass), *(extra_domains or [])})
    available_events = sorted({*_in_use_events(hass), *(extra_events or [])})
    return vol.Schema(
        {
            vol.Required(CONF_BASE_URL): cv.string,
            # Entirely optional: this component never requires or checks
            # it — it's only sent as a Bearer token if you fill it in, for
            # a receiving service that chooses to validate it itself.
            # Leave it blank for an unauthenticated POST, the expected
            # case on an internal network.
            vol.Optional(CONF_TOKEN, default=""): cv.string,
            # Nothing pre-checked in either checklist on first setup — the
            # user picks explicitly rather than being handed an
            # opinionated default. On reconfigure, add_suggested_values_to_schema
            # (see async_step_user) fills in what's already selected.
            vol.Optional(CONF_DOMAINS, default=[]): cv.multi_select(
                {domain: domain for domain in available_domains}
            ),
            vol.Optional(CONF_EVENTS, default=[]): cv.multi_select({event: event for event in available_events}),
        }
    )


class WebhookPublisherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for webhook_publisher."""

    VERSION = 1

    def __init__(self) -> None:
        self._base_url: str = ""
        self._token: str = ""
        self._domains: list[str] = []
        self._events: list[str] = []

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> dict[str, Any]:
        # Multiple entries are supported on purpose: each gets its own
        # independent state_changed/event listener and its own endpoint
        # map, so nothing conflicts — this is how you point different
        # domains/events at a different receiving service (a different
        # base URL).
        errors: dict[str, str] = {}

        if user_input is not None:
            domains = user_input[CONF_DOMAINS]
            events = user_input[CONF_EVENTS]
            if not domains and not events:
                errors["base"] = "nothing_selected"
            else:
                self._base_url = user_input[CONF_BASE_URL]
                self._token = user_input[CONF_TOKEN]
                self._domains = domains
                self._events = events
                return await self.async_step_endpoints()

        current = self._get_reconfigure_entry().data if self.source == SOURCE_RECONFIGURE else {}
        schema = _user_data_schema(
            self.hass,
            extra_domains=list(current.get(CONF_ENDPOINTS, {})),
            extra_events=list(current.get(CONF_EVENT_ENDPOINTS, {})),
        )
        if current:
            schema = self.add_suggested_values_to_schema(
                schema,
                {
                    CONF_BASE_URL: current.get(CONF_BASE_URL, ""),
                    CONF_TOKEN: current.get(CONF_TOKEN, ""),
                    CONF_DOMAINS: list(current.get(CONF_ENDPOINTS, {})),
                    CONF_EVENTS: list(current.get(CONF_EVENT_ENDPOINTS, {})),
                },
            )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> dict[str, Any]:
        """Entry point for the integration's "Reconfigure" action — same
        two-step flow as initial setup, pre-filled with the entry's
        current values (see async_step_user/async_step_endpoints), ending
        in an update-in-place instead of a new entry.
        """
        return await self.async_step_user(user_input)

    async def async_step_endpoints(self, user_input: dict[str, Any] | None = None) -> dict[str, Any]:
        if user_input is not None:
            endpoints = {domain: user_input[domain] for domain in self._domains}
            event_endpoints = {event: user_input[_EVENT_FIELD_PREFIX + event] for event in self._events}
            data = {
                CONF_BASE_URL: self._base_url,
                CONF_TOKEN: self._token,
                CONF_ENDPOINTS: endpoints,
                CONF_EVENT_ENDPOINTS: event_endpoints,
            }
            # Multiple entries are supported, so the title needs to tell
            # them apart in the integrations list at a glance.
            title = f"Webhook Publisher ({', '.join(sorted(self._domains) + sorted(self._events))})"
            if self.source == SOURCE_RECONFIGURE:
                return self.async_update_reload_and_abort(self._get_reconfigure_entry(), title=title, data=data)
            return self.async_create_entry(title=title, data=data)

        # prefix is purely a visual adornment in the frontend text field —
        # it's never part of the submitted value — so each field only
        # needs to hold the path, not the full URL. Defaults suggest a
        # reasonable path shape (the domain name itself; "events/<type>"
        # for events) — edit it if your receiving service routes
        # differently.
        prefix = f"{self._base_url.rstrip('/')}/"
        schema = vol.Schema(
            {
                **{
                    vol.Required(domain, default=domain): selector.TextSelector(
                        selector.TextSelectorConfig(prefix=prefix)
                    )
                    for domain in self._domains
                },
                **{
                    vol.Required(_EVENT_FIELD_PREFIX + event, default=f"events/{event}"): selector.TextSelector(
                        selector.TextSelectorConfig(prefix=prefix)
                    )
                    for event in self._events
                },
            }
        )
        if self.source == SOURCE_RECONFIGURE:
            current = self._get_reconfigure_entry().data
            suggested = dict(current.get(CONF_ENDPOINTS, {}))
            for event, path in current.get(CONF_EVENT_ENDPOINTS, {}).items():
                suggested[_EVENT_FIELD_PREFIX + event] = path
            schema = self.add_suggested_values_to_schema(schema, suggested)
        return self.async_show_form(step_id="endpoints", data_schema=schema)
