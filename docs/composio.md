# Composio for agents

Gives a workspace's agents the apps it connects through [Composio](https://composio.dev) (Gmail, Outlook, Slack, Google Calendar,
GitHub, Notion, HubSpot and hundreds more) as one MCP server. Code: `api-py/composio.py`, routes in `api-py/tool_accounts.py`,
per-turn server in `api-py/staff_wiring.py`, skill `skills/composio`, UI in `frontend/src/staffwire.js`. Set 2026-12-12.

## Setup (owner or admin)

1. the ☰ menu → Connectors → 🧩 Composio → Connect: paste the workspace's own Composio project API key
   (platform.composio.dev → project → Settings → API keys). Palverse checks it (`GET /toolkits`) and stores it encrypted.
   There is no Palverse fallback: every workspace pays for and owns its Composio project.
2. Agent Settings → Tools: tick **Composio** on the agents that should use it.
3. Connect apps: Connections → Composio → **Apps** (search, pick an app, sign in on Composio's page in a new tab, ↻ Refresh),
   or let an agent send the sign-in link in chat when it needs an app.

## How it works

- Composio REST v3.1 (`https://backend.composio.dev/api/v3.1`, header `x-api-key`).
- The workspace is one Composio user: `user_id = pv_<tenant>`. Its connected apps are shared by all of its agents.
- A session (`POST /tool_router/session` with `user_id` and `manage_connections {enable, callback_url}`) gives the MCP URL.
  It is cached on the `tool_accounts` row (`session_id`, `mcp_url`, `session_at`) for 12 hours; a new key clears it.
- Each turn of an agent with the Composio tool gets `mcp_servers.composio = {url, headers: {x-api-key}}`; its tools are
  `mcp__composio__*` (search, execute, manage connections). If Composio cannot be reached the turn runs without it.
  The MCP URL must be plain https without a query string (what the agent host accepts) or the session is refused.
- Apps → Connect: `POST /tool_router/session/{id}/link {toolkit, callback_url}` → `redirect_url` (a forgotten session is
  replaced once). Sign-ins return to `https://palverse.io/?composio=connected`.
- Apps list: `GET /connected_accounts?user_ids=pv_<tenant>`; Disconnect: `DELETE /connected_accounts/{id}`, only for an id
  in that list. Removing the key in Palverse keeps the apps in the Composio project.

## API (under `/api/wiring/<staff>`, owner or admin)

| Route | What |
|---|---|
| `PUT /connections/composio {key}` · `DELETE /connections/composio` | save or remove the key |
| `GET /connections/composio/apps` | `{apps: [{id, toolkit, status, alias, created}]}` |
| `POST /connections/composio/toolkits {q}` | up to 30 apps `{slug, name, logo, description, no_auth}`, most used first |
| `POST /connections/composio/link {toolkit}` | `{url}`: the Composio sign-in page for that app |
| `DELETE /connections/composio/apps/<id>` | disconnect one app |

Tests: `api-py/tests/composio_test.py` (fake Composio).
