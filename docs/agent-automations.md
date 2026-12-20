# Agent automations

Scheduled tasks an agent sets up for itself (Telegram: "every Monday 9am, draft the week's posts"). Code: `api-py/automations.py`,
skill `skills/automations` (grant `automation`). Set 2026-12-02.

## What an automation is

A prompt the agent runs on a schedule, in the chat it was created from, as if that chat had sent it. The reply goes to that chat.
Mongo `agent_automations`: `id` (`au_…`), `tenant_id`, `staff`, `wid` + `chat_id` (the chat), `name`, `prompt`, `cron` (5 fields) or
`at` (once, local time), `tz` (IANA), `enabled`, `next_at`, `last_at`, `last_status`, `runs`, `fails`, `by` (who asked, role).

## Who can do what

- The agent manages its own automations with `auto.py` (list, add, edit, pause, resume, run, delete) through
  `/api/agent/automations` with its per-turn skill token. The token records the chat and the requester's role
  (`skill_tokens.chat`); only an **owner or admin** in that chat may create, change, run or delete. Anyone may list.
- A run's turn has the role `automation`, so a run cannot set up automations or change AGENT.md.
- Anyone in the chat can send `/automations` to see the list. In Palverse, staff → 🧠 Channel & brain → **Automations** tab (owner or
  admin): each automation with its schedule, next and last run and status; Run now, Pause/Resume, Delete; its run history (last 30:
  trigger scheduled / run now / re-run, who, status running / done / failed / skipped, duration, the reply or error), and **Re-run**
  on a failed run. Settings API: `/api/wiring/<staff>/automations[/<id>[/run]]` (`automations.owner_api`).
- ☰ → 🧰 Tools → **📅 Calendar** (owner or admin; `frontend/src/calendar.js`): a month view of every agent's automations, read only. Past days
  show the runs (colour per agent, failed ones in red), later ones the planned times; Open goes to the agent's Automations tab. API:
  `GET /api/wiring/_/calendar?from=<ms>&to=<ms>` (`automations.calendar`, at most 45 days). Agents' own events: [agent-calendar.md](agent-calendar.md). Paused automations have no planned times.
- Run history: Mongo `agent_automation_runs` (`id` `ar_…`, `auto`, `trigger`, `by`, `started`, `finished`, `status`, `detail`); the
  outcome comes from the turn itself (`ctx['outcome']` set by `staff_wiring.work`).
- Limits: 20 per agent, at most one run every 15 minutes, paused after 5 failed starts in a row (chat unlinked, agent paused,
  no brain). A busy chat delays the run by 5 minutes. Resuming never replays missed runs. A one-time automation switches off
  after its run.

## Scheduler

`automations.watch` runs in the production API only (`PV_WORKERS`; a local copy on the same database never fires). Every 30 s it
claims due automations by moving `next_at` with a conditional update (so a run starts once), then starts `staff_wiring.work` for
that chat: the same path as a message, so the reply, attachments and skills behave the same.

Tests: `api-py/tests/automations_test.py` (cron engine incl. DST, API rules, claim-and-fire).

Webhook handlers: an automation can run on each event of one of the agent's webhooks instead of a schedule ([agent-webhooks.md](agent-webhooks.md)).
