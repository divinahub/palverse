# Workspace MCP servers for agents

Remote MCP servers a workspace connects once and switches on per agent (staff → 🧠 Channel & brain → **MCP** tab, owner or admin).
Code: `api-py/mcp_pool.py`, agent host `sitebuilder/service/remote_agents.py` (`workspace_mcp`). Set 2026-12-02.

## A server

Mongo `mcp_servers`: `id` (`mcp_…`), `tenant_id`, `name` (lowercase; the agent sees its tools as `mcp__<name>__<tool>`), `url`
(https), `auth`, `status` (`ready`, `needs_auth`, `error`), `error`, `tools` (names and descriptions from the last check).

| Sign-in | How |
|---|---|
| **None** | No credentials |
| **Token** | Pasted once, stored encrypted; sent as `Authorization: Bearer <token>`, or as `<Header>: <token>` with another header name |
| **OAuth** | MCP authorization: discovery (`WWW-Authenticate` resource metadata, `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`), client identification (below), authorization code with PKCE (S256) and the `resource` parameter. The browser returns to `https://palverse.io/api/mcp/callback` (a one-time state, `mcp_oauth_states`, binds the workspace and server; 15 min). Access and refresh tokens are stored encrypted and refreshed a minute before they expire; a failed refresh sets `needs_auth` (Sign in again). |

**Client identification.** A server whose metadata says `client_id_metadata_document_supported` gets Palverse's Client ID Metadata
Document as its client: `client_id = https://palverse.io/api/mcp/client.json` (public, `mcp_pool.client_document`: name, logo,
redirect URI, public client). The server fetches it, so it sees a client proven by palverse.io and does not show the "registered
anonymously" warning that dynamic registration causes (e.g. Composio). Other servers get dynamic client registration as "Palverse" with its logo and website (`logo_uri`, `client_uri`; `oauth.reg = 2`;
older registrations are redone once at the next Sign in). Such servers may still label the client unverified: Composio's
`connect.composio.dev` does not advertise metadata documents (checked 2026-12-12), so its consent page keeps that warning but shows the logo.
A server set up before 2026-12-12 moves to the document at its next Sign in (`oauth.cimd_checked`); its tokens are kept until then.

Test lists the server's tools (initialize + tools/list, JSON or SSE answers).

## Agents

An agent's choice is `staff_wiring.brain.mcp` (server ids from its workspace), kept when its brain changes. Each turn, Palverse sends
`mcp_servers` = `{name: {url, headers}}` with fresh tokens (`mcp_pool.session_servers`); the agent host checks them (plain https,
short printable headers, names not taken by skills), writes them with the skills' MCP servers into the turn's `mcp.json` (0600,
outside the workspace, removed after the turn) and allows `mcp__<name>`. Changing an agent's servers starts its next conversation
fresh. Deleting a server removes it from every agent.

Tests: `api-py/tests/mcp_pool_test.py` (fake MCP + OAuth server), `staff_wiring_test.py`, `sitebuilder/service/tests/test_remote_agents.py`.
