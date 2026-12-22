# Agent self-service: tools, MCP servers and the team from a chat

An owner or admin can ask any agent in its chat (Telegram) to give itself a tool, add or attach an MCP server or connect an
account, and can ask the Business Owner agent (Alex) to add a new agent. Code: `api-py/agent_manage.py`, skills
`skills/agent-tools` and `skills/agent-team`. Set 2026-12-09.

## Who may do what

| | Anyone in the chat | Owner / admin in the chat (`sender_role`) |
|---|---|---|
| Every agent (`agent-tools`, grant `manage`) | `status`: its tools, the workspace's MCP servers, what may be connected | switch its own skills on/off; write, install and remove workspace skills, also from a GitHub link ([agent-skills.md](agent-skills.md) → Workspace skills, Skills from GitHub); add, attach, detach, test, delete MCP servers; connect accounts (secure link); OAuth sign-in links |
| Business Owner only (`agent-team`, grant `team`) | – | list the team; add an agent (plan limit and the console's `custom_agents` switch apply) with a brain from the Brain Pool (default: Alex's), tools and AGENT.md instructions; a secure link for its Telegram bot token |

- Agents asking each other for information (skill `colleagues`, always on) is in [agent-colleagues.md](agent-colleagues.md).
- Both skills are **always on**: `staff_wiring.auto_skills` adds them to each Claude Code turn of a staff agent (agent-team only for
  the agent marked `default`). They are never stored in `brain.tools` and are hidden from the Tools list in Agent Settings.
- Changes go through `staff_wiring.settings(..., agent=True)`: the same checks as Agent Settings with the **workspace's** permissions
  (never the platform owner's), recorded with the requester's email. A change to the agent's own tools or MCP servers does not wait
  for or reset its running turn; the next turn starts a fresh session (the revision includes tools) that sees the recent chat.
- **Shell is always on for every agent** since 2026-12-09 (`staff_wiring.auto_skills`; customer workspaces run it in the agent host's sandbox,
  ours on the host; the console's command list still limits it). It is not offered in Tools. Automation runs (role `automation`) and members cannot
  change anything.
- An agent created from a chat is run by Palverse: the self-report API key `create_custom_agent` mints is revoked unseen.

## Credentials never pass through a chat

Chat messages are kept (the chat log, `LOG_KEEP`, Telegram's own history, the agent's session), so:

1. **Secure input links.** For a key the agent runs e.g. `manage.py connect airtable` / `mcp-add … --auth token` / `team.py
   telegram <id>`. Palverse returns `https://palverse.io/api/secret/pvk_…`: Mongo `secret_inputs` keeps only its SHA-256 hash, the
   kind (`mcp`, `tool`, `email`, `llm`, `telegram`), target and asking chat, never the key. The page (no login; the link is the
   permission; `no-store`, `noindex`, `no-referrer`, strict CSP) asks for the fields Agent Settings would, and on submit stores the key
   encrypted where the tool reads it (`mcp_pool.secret_fields`, `tool_accounts.connect`, `tool_accounts.llm_api`, the channel setup),
   then posts "✅ … connected" in the chat. One use (claimed atomically), 30 minutes, 5 tries for a wrong key; the status (never the
   key) is kept a day for `manage.py link sec_…`. Errors are logged by type only (an error text could quote the key).
2. **OAuth** (MCP servers, Composio apps: `manage.py connect-app googledrive`) uses sign-in links as in Agent Settings: no key exists to type.
3. **Keys pasted anyway** (`agent_manage.redact`: OpenAI/Anthropic `sk-…`, GitHub, Slack, Airtable PAT, Supabase, Google `AIza…`,
   AWS, Telegram bot tokens, JWTs, Palverse tokens, private keys, `password: …`/`api key = …`) are replaced by `[secret removed]` in
   `staff_wiring.hook` before the message is logged, stored or given to the agent; the bot deletes the Telegram message (private
   chats; in groups it needs admin rights, otherwise it asks the person to delete it) and explains the secure link.

## API (per-turn skill tokens)

`/api/agent/manage` (scope `manage`): `GET` overview · `PUT /tools {add, remove}` · `POST /connect/<airtable|supabase|buffer|speech|email|llm|drive>`
· `POST /mcp {name, url, auth, attach}` · `POST /mcp/<id>/(attach|detach|token|signin|test)` · `DELETE /mcp/<id>` · `GET /links/<sec_id>`.
`/api/agent/team` (scope `team`, Business Owner only): `GET` · `POST {name, role, brain, tools, instructions}` · `POST /<id>/telegram`.
`/api/secret/<pvk_…>`: `GET` the form, `POST` (form-encoded) the key.

## Deploy

The agent host must accept the grants `manage` and `team` (`sitebuilder/service/skills.py` `GRANTS`): deploy the service there
first, then `skills/deploy.sh`, then the Palverse API. Until the host offers the skills, `auto_skills` adds nothing. On the first
turn after the deploy every agent starts a fresh session once (its tool list changed).

Tests: `api-py/tests/agent_manage_test.py` (redaction, the secure link's single use and that no key is stored, roles, Shell, team).
