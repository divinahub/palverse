# How Palverse fits together

Palverse is a 3D "office" where a team of AI agents works for a business. People see the agents at their desks, give them work
in chats (Telegram) or in the app, and the agents run on AI "brains" (Claude Code or Codex sessions) with tools ("skills").

```
 browser ──► site/ (frontend bundle) ──► api-py/  (FastAPI, one process)  ──► MongoDB
                                            │
 Telegram ─► webhook ───────────────────────┤ staff_wiring: chat ⇄ brain
 bots ──────► /api/events (bot protocol) ───┤
                                            └─► agent host (sitebuilder/service): brain sessions, skills, sandbox,
                                                   Website Builder jobs, Remote Chrome  ──► model gateway (sitebuilder/gateway)
 optional services: tg/ wa/ zalo/ fb/ (channel readers), insights/ (Customer Insights), desktop-agent/ (a person's computer)
```

## The pieces

| Folder | What it is |
|---|---|
| `frontend/` | The app: plain ES modules, Three.js for the office, built by esbuild into `site/assets/office.js`. `main.js` is the 3D scene; each panel has its own module (`staffwire.js` Agent Settings, `sitebuilder.js` Website Builder, `billing.js`, ...). |
| `site/` | Static files served as they are: `index.html`, 3D models and textures (`assets/`), brand files. |
| `api/` | Runtime files mounted at `/app`: `bots.json` (the default workspace's agents), the login and marketing pages. |
| `api-py/` | The API. `app.py` is the core (sign-in, workspaces, members, events, issues, billing, mail, Video Maker, ...); features that grew big live in their own modules (table below). |
| `sitebuilder/service/` | The **agent host**: runs brain sessions (Claude Code / Codex) per agent workspace, loads skills, runs customer turns in a gVisor sandbox, builds and publishes websites, Remote Chrome on a Selenium Grid. The API talks to it with a bearer token. |
| `sitebuilder/gateway/` | The only network peer of a build job container: forwards allowed model calls and counts usage. |
| `skills/` | Skills an agent can be given: a folder with `SKILL.md` (instructions), `palverse.json` (policy) and scripts. See [writing-skills.md](writing-skills.md). |
| `insights/`, `tg/`, `wa/`, `zalo/`, `fb/` | Optional services: Customer Insights collection, read-only channel readers. Each has its own container. |
| `desktop-agent/` | An app people install so agents may use their computer (with permission). |

## API modules (`api-py/`)

| Module | Does |
|---|---|
| `app.py` | Routes and core features. Look for `if p == '/api/...'` blocks; each feature has a header comment (`# ---- v203: billing ...`). |
| `staff_wiring.py` | Agent Settings: channels (Telegram), brains, the Brain Pool, auto-rotate, tools, and routing a chat message to a brain turn (`inbound` → `work`). |
| `remote_agents.py` | The API side of the agent host (forwarding, brain specs). |
| `agent_manage.py`, `agent_ask.py`, `agent_issues.py`, `agent_calendar.py` | What agents can do from their own chats: change their tools, ask colleagues, manage issues, add calendar events. |
| `automations.py`, `webhooks.py`, `sheet_watch.py` | Scheduled agent tasks, inbound webhooks, Google Sheet watches. |
| `mcp_pool.py`, `composio.py`, `data_tools.py`, `google_drive.py`, `tool_accounts.py` | Outside tools an agent can use and the accounts behind them. |
| `devices.py`, `desktop_view.py` | Paired computers (desktop agent). |
| `blobstore.py`, `public_files.py`, `workspace_files.py` | Files: local disk or R2, public links, an agent's workspace. |
| `tenant_admin.py`, `system_settings.py`, `resource_limits.py`, `backups_admin.py` | The platform console (the platform owner's admin workspace). |
| `protocol.py` | The public bot protocol (`/docs`). |

## Core ideas
- **Workspace (tenant):** everything is scoped by `tenant_id`. A person has a membership (`owner`, `admin`, `member`) per workspace.
  The platform owner (`PV_OWNER_EMAIL`) runs the platform console.
- **Agent (staff):** one AI staff member of one workspace, identified by `(tenant, staff)`. Its settings are its "wiring"
  (`staff_wiring` collection): channel, brain, tools, MCP servers. Each agent has its own workspace folder on the agent host.
- **Brain:** a Claude Code or Codex login in the workspace's Brain Pool (`staff_brains`). Brains are assigned to agents; tools
  belong to the agent, not the brain.
- **Skill:** a folder in `skills/`. Palverse mints a short-lived token per turn for the API scopes a skill needs (`grants`),
  so scripts never hold long-lived credentials.
- **Events:** bots and agents post to `/api/events`; the office shows them live over SSE (`/api/stream`).

## A chat message, end to end
1. Telegram calls `/api/hooks/telegram_bot/<wiring id>`; the API checks the secret and answers at once.
2. `staff_wiring.inbound` finds the chat, handles commands (`/new`, `/brains`, ...), else starts `work()` in the background.
3. `SessionBrain.run` asks the agent host for a session (or continues one) with the agent's tools, MCP servers and per-turn tokens.
4. The agent host runs Claude Code / Codex in the agent's workspace (in the sandbox for customer workspaces) and streams events.
5. The reply (and any files) goes back to the chat; the turn is recorded for the office and the brain's health (`brain_outcome`).

## Data
MongoDB, database `palverse`. Main collections: `tenants`, `memberships`, `events`, `issues`, `staff_wiring`, `staff_brains`,
`staff_convos`, `automations`, `bill_*`, `ins_*` (Customer Insights), `vm_*` (Video Maker), `builder_*` (agent host state).
Indexes are created at startup (`startup()` in `app.py` and each module's `ensure_indexes`).

## Tests
`api-py/tests/*_test.py` are plain scripts with fakes (in-memory Mongo, fake Telegram, fake agent host); `pytest api-py/tests`
runs them all. `sitebuilder/*/tests` use pytest directly; `frontend/src/*.test.mjs` use `node --test`.
