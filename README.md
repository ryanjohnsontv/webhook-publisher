# Webhook Publisher

A Home Assistant custom component that POSTs a lightweight webhook ping to a service you run whenever a watched entity's state changes, and/or forwards raw Home Assistant events verbatim. Home Assistant's REST API has no push mechanism of its own — this fills that gap for anything that isn't a native WebSocket consumer.

Built for [`hare-automations`](https://github.com/ryanjohnsontv/hare-automations), a reference implementation of Home Assistant automations driven by REST + webhooks instead of a persistent WebSocket connection — but there's nothing `hare-automations`-specific here; point it at anything that can receive a JSON POST.

## What it sends

Each state change mirrors what a live WebSocket subscription delivers for a `state_changed` event:

```json
{
  "entity_id": "light.kitchen",
  "old_state": { "state": "off", "attributes": { ... }, ... },
  "new_state": { "state": "on", "attributes": { ... }, ... }
}
```

Both sides come straight from the event, not a follow-up REST fetch — some entities (scripts, for instance) pulse through a value too quickly for a refetch to reliably catch it. `old_state`/`new_state` are `null` for a newly-created or just-removed entity.

Forwarded raw events are posted as-is (the event's own data dict), unwrapped.

## Install

**Via HACS**: add this repository as a custom repository (category: Integration), then install "Webhook Publisher" from HACS.

**Manually**: copy `custom_components/webhook_publisher` into your Home Assistant config's `custom_components/` directory, then restart Home Assistant.

## Configure

**Settings → Devices & Services → Add Integration → Webhook Publisher.** Two steps:

1. **Server address** (e.g. `192.168.1.50:8090`), an optional shared token (sent as a `Bearer` header if set — the receiving service decides whether to check it), and a checklist of which entity domains and/or raw event types to forward. Both checklists are built from whatever's actually running on your instance right now, not a fixed list.
2. **Endpoint paths** — one field per domain/event you selected, pre-filled with a sensible default (the domain name itself; `events/<type>` for events), shown with your server address as a prefix so it's clear what the full request URL will be.

You can add more than one config entry if different domains/events need to go to different services. Use the integration's **Reconfigure** action to change an existing entry's selections later — nothing already working gets silently dropped just because, say, an entity was temporarily removed.

## Registry lookup (bonus)

`GET /api/webhook_publisher/registry` — not called by anything by default, but available for a consumer that wants a lightweight device/entity registry dump without its own WebSocket connection to Home Assistant. Protected by the same long-lived token every other `/api/*` endpoint uses.

## Security note

The shared token is optional and never validated by this component itself — it's just attached as a `Bearer` header for the *receiving* service to check if it wants to. Treat this the way you'd treat any other unauthenticated local-network service: fine for a receiver on a trusted internal network, not something to expose to the internet as-is.

## Feedback

Issues, questions, and PRs are welcome — this is early, and real-world feedback (what broke, what's confusing, what's missing) is genuinely useful.
