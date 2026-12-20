# Agent skills

Each folder here is one skill a Palverse agent can be given (staff → 🧠 Channel & brain → Tools for agent). The agent host
reads this folder from `RA_SKILLS_DIR` (default `/opt/palverse-sitebuilder/skills`): copy it there when you deploy the agent host.
New to skills? Start with [docs/writing-skills.md](../docs/writing-skills.md).
Full design: [docs/agent-skills.md](../docs/agent-skills.md).

```
<id>/SKILL.md        front matter: name (= folder name), description (when to use it); then the instructions
<id>/palverse.json   the Palverse policy (below)
<id>/...             scripts the skill runs (no secrets: credentials stay in Palverse or in files the agent cannot read)
```

`palverse.json` (`{dir}` = this folder on the agent host):

| Field | Meaning |
|---|---|
| `label`, `category`, `summary`, `help`, `risk` (`low`/`medium`/`high`) | How Palverse shows it. `category` is the tool group the Tools lists filter by: `Marketing`, `Sales`, `Content`, `Performance` or `Productivity` (frontend/src/tool-groups.mjs) |
| `tools` | Claude tools it needs, within `Bash`, `Read` |
| `allow` | The exact commands it may run: `Bash(<absolute path or python3 /absolute/script>:*)` only (and `Bash(sleep:*)`) |
| `deny` | Extra `Read(//path)` rules to block (e.g. a credentials file next to its scripts) |
| `requires` | Absolute paths that must exist on the agent host; the skill shows as unavailable without them |
| `grants` | Palverse API scopes to mint a per-turn token for (`mail`, `video`, `image`, `speech`, `automation`, `drive`, `airtable`, `supabase`, `chrome`, `manage`, `team`, `colleagues`, `issues`; see `GRANTS` in sitebuilder/service/skills.py): env `PALVERSE_API`, `PALVERSE_TOKEN_MAIL` |
| `hooks` | Shared behaviours: `browse_url` (pre-capture a linked page), `screenshot` (send the turn's last screenshot back) |
| `agent_only` | Only for agents (a staff member), because it acts as that staff |
| `mcp` | A remote MCP server: `{"url": "https://…", "secret": "<name>"}`. The server is named after the skill (tools `mcp__<id>__*`, all allowed). The bearer token lives on the agent host in `/opt/palverse-sitebuilder/secrets/mcp/<name>.token` (root, 0600), sent as `Authorization: Bearer <token>`, or as `<header>: <token>` with `"header": "xi-api-key"`; the skill shows as unavailable until it exists |

A skill that breaks a rule is not loaded; `GET /agents/skills` on the agent host lists it under `invalid` with the reason.
The agent can always read its own skill folder, so SKILL.md, scripts and references are available to it on demand.
Shell is not a skill: it is a permission defined in `sitebuilder/service/skills.py`.

These are *system skills*. Workspaces can also have their own skills, written and installed by their agents from a chat
(`ws-<name>`, never in this folder): docs/agent-skills.md → Workspace skills.

Add a skill: create the folder, run `python3 sitebuilder/service/skills.py skills` to validate it, deploy, then tick it on the agent.
