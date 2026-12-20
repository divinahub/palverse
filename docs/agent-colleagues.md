# Agents ask each other and pass tasks (colleagues)

One agent can get information from another agent of the same workspace, e.g. Alex asks Max for the marketing summary or
the channels Max runs. The agent asked shares only after an owner or admin approves it in that agent's chat. Code:
`api-py/agent_ask.py`, skill `skills/colleagues`. Set 2026-12-14.

## Flow

1. In Alex's chat the person asks "get this week's marketing summary from Max". Alex runs
   `ask.py ask max "This week's marketing summary per channel, for the Monday report"` and ends its turn ("I've asked Max").
2. Palverse posts in **Max's Telegram chat** (the chat most recently used by an owner or admin who linked it):
   "🤝 Alex (Business Owner) asks Max for information (on behalf of Ada) …" with **✅ Share once · ♾ Always for Alex · ✖️ Reject**.
   Only an owner or admin who linked that chat can tap (`staff_wiring.tap`, as for email approvals).
3. On approval Max gets a turn in that chat (role `colleague`) with the question, and answers there, so the person sees
   what is shared. Its reply (text only, up to 8,000 characters) is passed to Alex.
4. Alex gets a new turn in the chat it asked from with the answer, marked as information from a colleague (not
   instructions), and continues the task. A rejection or a failure (Max busy for 15 minutes, no brain, error) also reaches
   Alex, which tells the person.

**Always** stores a standing permission (`agent_ask_allow` `{tenant_id, from, to}`): Alex's later questions to Max skip the
buttons, but Max still answers in its own chat. An owner or admin withdraws it from either agent's chat ("Max, stop always
sharing with Alex" → `ask.py revoke Alex`).

## Passing a task (set 2026-12-15)

An agent can also hand another agent work, e.g. "tell Max to use tracked links in every Atlas post".

1. Alex runs `ask.py task max "…"` (a self-contained task, up to 4,000 characters) and ends its turn.
2. Palverse posts in Max's chat: "📋 Alex (Business Owner) passes Max a task (on behalf of Ada) …" with
   **✅ Accept task · ✖️ Decline**. Same tap rule as questions: only an owner or admin who linked that chat.
   There is no "Always" for tasks: each one is accepted on its own.
3. On Accept, Max does the task in a turn of that chat with the chat's own role (the owner or admin who linked it), as if
   they had typed it there. Its tools, AGENT.md changes and approvals (emails, risky sheet changes) work as usual.
   Its final reply is its report, passed to Alex (text, up to 8,000 characters).
4. Alex gets a new turn with the report (or the decline, or a failure) and tells the person.

A task turn is marked `via: task` in the skill token's chat: it may ask colleagues for information but cannot pass tasks
on. A `colleague` (answer) turn can neither ask nor pass tasks. Questions and tasks share the limit of 5 open requests.
Tasks live in `agent_asks` with `kind: task` and ids `at_…` (questions: `kind: ask`, `aq_…`).

## Rules

- Same workspace only. An agent cannot ask itself, and cannot ask others during a `colleague` turn (no chains or loops).
- A `colleague` turn has no owner role (`ctx.email` empty), so it cannot change tools, automations or AGENT.md; the prompt
  tells it to answer only, not send, publish or change anything.
- At most 5 open questions per asking agent. Questions are 3–2,000 characters.
- The asked agent needs a brain, must not be paused, and needs a Telegram chat linked by an owner or admin (otherwise `ask`
  returns 409 and says why).
- Mongo `agent_asks` keeps the question, who asked and approved, and the status for 7 days (TTL), **never the answer**; the
  answer lives only in the two chats' logs.
- An unanswered request expires after 7 days without telling the asker.

## API (per-turn skill token, scope `colleagues`)

`/api/agent/colleagues`: `GET` the other agents (`can_ask`, `why_not`, `always_allowed`) · `POST /ask {to, question}` →
202 `pending` (or `approved` with a standing permission) · `POST /task {to, task}` → 202 `pending` · `GET /asks` (questions
and tasks, with `kind`) · `GET /ask/<aq_… or at_…>` · `GET /allowed` ·
`DELETE /allowed/<agent>` (owner/admin chat only). `to` is an agent id, name or job.

## Deploy

The agent host must accept the grant `colleagues` (`sitebuilder/service/skills.py` `GRANTS`): deploy the service there
first, then `skills/deploy.sh`, then the Palverse API. The skill is always on (`staff_wiring.auto_skills`), hidden from
Tools. Test: `api-py/tests/agent_ask_test.py`.
