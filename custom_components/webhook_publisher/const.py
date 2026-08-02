"""Constants for the webhook_publisher integration."""

DOMAIN = "webhook_publisher"

CONF_BASE_URL = "base_url"
CONF_TOKEN = "token"
CONF_DOMAINS = "domains"
CONF_ENDPOINTS = "endpoints"
CONF_EVENTS = "events"
CONF_EVENT_ENDPOINTS = "event_endpoints"

# Neither the domain nor the event checklist restricts to a fixed
# candidate list — config_flow.py's _in_use_domains/_in_use_events scan
# hass directly (states for domains, hass.bus.async_listeners() for
# events) and offer whatever's actually there. Selecting one your
# receiving service doesn't handle is only ever a wasted POST, not a
# failure on the HA side, so there's no need to pre-filter or guarantee
# any particular entry — a running Home Assistant instance always has
# some of both. Nothing is pre-checked by default in either checklist —
# the user picks explicitly.


def endpoint_url(base_url: str, path: str) -> str:
    """Join base_url (e.g. "192.168.1.50:8090", as entered on the first
    config flow step) and path (e.g. "light", as entered on the endpoints
    step) into the full URL _post_json posts to. base_url may already
    include a scheme (e.g. "https://...") — only bare host:port gets
    "http://" prepended, since that's the common case for a webhook
    consumer on the local network, whatever language it's written in.
    """
    if not base_url.startswith(("http://", "https://")):
        base_url = f"http://{base_url}"
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"
