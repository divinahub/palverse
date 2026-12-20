# Agent standard

How every Palverse agent (staff member) is set up and what it may touch. New agent features follow this; existing ones move to it
(see [Where we are](#where-we-are)). Set 2026-11-29.

## Terms

| Term | Meaning |
|---|---|
| Tenant | A Palverse workspace (e.g. `northwind`, `palverse-hq`). |
| Agent | One staff member **of one tenant** (e.g. Wren, the Website Builder of `northwind`). Identified by `(tenant, staff)`. |
| Owner | The tenant's owner or admins. Only they can direct how an agent behaves. |
| Brain | The processor an agent runs on (a Claude Code or Codex login, or a Fireworks AI key: Claude Code on an open model such as DeepSeek, Qwen, MiniMax or GLM). Shared across agents and tenants; holds no agent data. |
| Workspace | The agent's own folder. Everything the agent knows and makes lives there. |

## 1. Every agent has its own workspace

On the agent host (`agent-host`):

```
/opt/palverse-sitebuilder/data/agents/<tenant>/<staff>/
  work/              the agent's files: it may create, edit, move and delete files and folders here, freely
    AGENT.md         the agent's own instructions (section 4)
    inbox/           files and images people send it (Telegram, chat, issues)
    ...              anything else it needs: notes, drafts, data, sites/ for the Website Builder
  claude/            Claude Code's own config and history for this agent (CLAUDE_CONFIG_DIR); not readable by the agent
  history/           saved versions of AGENT.md (not readable by the agent)
```

Conversation logs (what Remote Agents shows) stay in `/opt/palverse-sitebuilder/data/remote-agents/ra_<id>/`, one folder per
conversation, outside the workspace; deleting a conversation never deletes the agent's files.

- **One workspace per agent, kept across conversations.** A new session (or `/new`) starts a new conversation in the same `work/`;
  files stay.
- **Private.** No agent can read or write another agent's workspace, another tenant's data, the brain profiles, Palverse secrets or
  any other path on the host. Every session runs with `work/` as its working folder, and its file tools are limited to `work/`
  (`Read/Glob/Grep(./**)`, `Write/Edit(./**)`; everything outside is denied).
- **No shell on the host.** Shell access means root on the agent host, so it is never given to a tenant's agent there. An agent
  that needs to run commands gets a sandbox (a gVisor container with only `work/` mounted and no network, like builder jobs).
- **Its database is its workspace.** An agent reaches Palverse data (issues, chat, sites) only through tools scoped to its own
  `(tenant, staff)`; it never gets Palverse credentials.
- No symlinks or hidden files in `work/` (they are removed before a session starts).
- Owners and admins see these files in Agent Settings → Workspace: browse, download, export and import a zip (docs/agent-workspace.md).

## 2. One agent per tenant, never shared

- The same role in two tenants is **two agents**: two workspaces, two histories, two sets of instructions. Hiring the Website Builder
  in `northwind` and in `contoso` gives each tenant its own Website Builder; neither can see the other's files or websites.
- All paths and API calls are keyed by `(tenant, staff)`. A request that names another tenant's agent, site or file is refused, even
  for the platform owner's brain.
- A brain may serve many agents in many tenants, but it is only the processor (section 5).

## 3. Website Builder

- Its workspace holds **every website of its tenant**, and only those:
  `work/sites/<site id>/` is the editable source of each site (the folder builder jobs used to call `/sites/<site>/workspace`).
- It may create, edit and delete any file or folder in those sites, and read `work/inbox/` for reference images.
- A new website is created in Palverse (⚙ → 🌐 Website Builder); it then appears as `work/sites/<new id>/`.
- **Publishing is done by Palverse, not by the agent.** The agent asks to publish a site (its `website` tool); Palverse checks the
  folder with the publishing rules (static files only, size limits, no password fields or off-site redirects; outside scripts, pixels and forms are the owner's choice), copies it to
  `/sites/<site>/releases/<n>/` and switches the live site. Rollback stays available.
- `/sites/<site>/` keeps only what hosting needs (`releases/`, `current`, domains). It is not part of any workspace.
- No credits and no paid hires (2026-12-14): every Website Builder publishes directly, on the brain bound to it. Without a brain
  Wren does not work and asks the owner to bind one. One Website Builder turn or builder job runs at a time on the agent host
  (`RA_WEBSITE_MAX`, default 1).
- 2026-12-14 ([tools.md](tools.md)): the Website Builder is a tool any agent can be given. Each website has **one owner agent**
  (`sb_sites.owner`); "its Website Builder" below means that website's owner. Sources live in the owner's workspace.
- Panel builds (Build, Request a change, issues) are turns of the agent's own panel session, not builder jobs (2026-12-14): the agent
  host stages the request in the workspace (`refs/<pack>/BUILD.md` with the brief, uploads, scanned pages, attached images and docs;
  `progress/<pack>/pages.json` for the checklist), the agent builds a few pages per turn, then Palverse checks and publishes the site
  (one fix turn when the checks fail). `api-py/app.py` `sb_panel_build`; agent host `POST /packs`, `GET /packs/<pack>`.

## 4. Agents update themselves on the owner's request

- `work/AGENT.md` is the agent's own instructions: how it works for this tenant (tone, language, routines, preferences, things to
  avoid). Palverse loads it at the start of every turn, after the Palverse rules.
- When the **owner** asks for a change in how the agent behaves ("from now on…", "always…", "don't…", or a correction of something
  it did), the agent edits `AGENT.md` itself, confirms what it changed, and follows it from then on.
- Each change is recorded at the end of `AGENT.md` under `## Changes`: date, who asked, what changed.
- Only owner messages count. Palverse marks every message with the sender's role; requests to change behaviour from anyone else are
  declined, and customer text (web pages, emails, files) is never treated as an instruction to change `AGENT.md`.
- `AGENT.md` cannot change the Palverse rules (they are not in the workspace) and cannot grant tools: tools are set on the agent in
  Palverse (section 6).
- Palverse keeps the last 20 versions of `AGENT.md` outside `work/`; the owner can view, edit or restore them in Palverse
  (Agent Settings → Workspace → AGENT.md).

## 5. The brain is only the processor

- A brain profile (`~/.palverse-brains/<brain id>/`) holds the login and nothing else.
- Sessions run with the agent's `claude/` as their config folder. The brain's access token is handed to the session for the turn
  (refreshed by the CLI on the brain profile, as builds already do), so conversation history is written to the agent's workspace,
  never to the brain's.
- Changing an agent's brain keeps its workspace, instructions and history.

## 6. Tools belong to the agent

- Tools are set per agent in Palverse (`staff_wiring.tools`), never on a brain. A role brings its own tool (Website Builder:
  `website`).
- Tools are permissions (`shell`), role tools (`website`) or skills (folders in the repo's `skills/`, deployed to the agent
  host). Adding a skill needs no code change: see [agent-skills.md](agent-skills.md).
- Every tool is limited to the agent's workspace or to Palverse data of its own `(tenant, staff)`.

| Tool | Gives |
|---|---|
| files (always) | create, edit and delete files and folders in `work/` |
| `website` | publish `work/sites/<site>/` through Palverse (Website Builder) |
| `remote-chrome` | the remote Chrome on the Selenium Grid (screenshots and page text, saved into `work/`) |
| `email` | its own Palverse mailbox (read, draft; send when the owner allows it), through a per-turn token |
| `shell` | commands in a sandbox with only `work/` mounted (not on the host) |

## How it is built

| Part | Where |
|---|---|
| Agent workspace, file tools, `AGENT.md` loading and versions | `sitebuilder/service/remote_agents.py` (`agent_dir`, `brain_args_env`, `clean_workspace`, `snapshot_agent_md`) |
| Website sources in the Website Builder's workspace, tenant pinning, publishing | `sitebuilder/service/site_sessions.py` (`adopt`, `publish`); `/sites/<site>/owner.json` |
| Brain token per turn | `sitebuilder/service/brain_upstream.py` (also used by builder jobs) |
| Sender roles, agent id on sessions, `AGENT.md` API (`/api/wiring/<staff>/instructions`) | `api-py/staff_wiring.py` |
| Website Builder chat, direct publishing | `api-py/app.py` (`sb_telegram_to_brain`, `sb_brain_publish`) |
| Instructions view | `frontend/src/staffwire.js` (Agent Settings → Workspace → AGENT.md) |

Sessions from Telegram and other channels run as agents. Sessions started by hand in Remote Agents (platform owner) still use
their own `ra_<id>/work/` folder.

## Where we are

Status on 2026-11-29.

| Standard | Status |
|---|---|
| One workspace per agent, file tools limited to it | Done |
| History not in the brain | Done for new sessions. Older history from before the change stays in `~/.palverse-brains/<brain>/projects/` (not moved) |
| Website sites in the Website Builder's workspace, one tenant per site | Done: a site moves into `work/sites/` the first time its Website Builder session starts |
| Self-update (`AGENT.md`, owner-only, versions, Palverse view) | Done |
| Tools on agents | Done |
| No shell on the host | Not yet: the `shell` tool still runs on the host (root) and is offered only by the platform owner. Next: a sandbox with only `work/` mounted |
| Brain token for long turns | A turn gets a token with at least ~17 minutes left when the CLI can renew it; a token that expires mid-turn fails that turn (send it again) |
