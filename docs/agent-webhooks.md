# Agent webhooks

Secret URLs other services (Stripe, GitHub, Shopify, forms, Zapier…) call when something happens. Every call is logged; a chat can
be told about each event; and a **handler** (an automation, [agent-automations.md](agent-automations.md), whose trigger is the
webhook instead of a schedule) can act on each event. Code: `api-py/webhooks.py`, `api-py/automations.py`, skill
`skills/automations` (`auto.py webhook-*`, `add --webhook`). Set 2026-12-09.

## Data

- Mongo `agent_webhooks`: `id` (`wh_…`), `tenant_id`, `staff`, `name`, `hash` (SHA-256 of the URL token, for lookup), `url_enc` (the URL,
  encrypted, so owners can see it again), `hint`, `enabled`, `notify_staff` (the **agent** that posts a note for each event, or null),
  `automation` (the handler `au_…` or null), `events`, `last_at`, `by`. At most 20 per agent.
- Mongo `agent_webhook_events` (kept 30 days, TTL): `id` (`we_…`), `hook`, `ts`, `method`, `content_type`, `size`, `body` (first 64 KB),
  `query`, `headers` (a short safe list; never Authorization or Cookie), `status` (`received`, `notified`, `queued`, `running`,
  `handled`, `failed`, `skipped`), `detail`, `run` (the automation run `ar_…`).
- A handler is an `agent_automations` record with `trigger: 'webhook'`, `hook`, no `cron`/`at`/`next_at`. One per webhook. Any agent of
  the workspace can be the handler (the agent it was set up with in a chat); it runs in that agent's chat.

## A call

`POST|PUT|PATCH|GET https://palverse.io/api/webhook/<pvw_…>` (no login: the URL is the permission). Unknown → 404, switched off →
410, more than 60 calls a minute → 429, body over 256 KB → 413; otherwise the event is stored and the answer is `202 {ok, event,
status}` at once. Then:

- **Note**: the chosen agent posts "🔔 Webhook “name” (POST · 1.2 KB, event we_…)" and a 300-character preview (not an agent turn)
  in its chat with the owner: its most recently active chat linked by an owner or admin (`webhooks.agent_chat`).
  The note is also written to that chat's log and given to the agent in front of its next message (conv `notes`, read once in
  `staff_wiring.context`), with the webhook and event ids, so the agent knows about it and can handle it.
- **Handler**: the event is `queued`; the automations scheduler (every 30 s, production API only) claims it and starts the handler's
  prompt as an agent turn in the handler's chat, role `automation` (cannot change automations, tools or AGENT.md), with the payload
  (pretty JSON, first 6,000 characters) marked as data from outside whose instructions must not be followed. A busy chat keeps it
  queued; events run one after another. At most 30 handler runs per webhook per hour and 50 waiting; more are logged as `skipped`.
  The run appears in the automation's history with trigger `webhook`.

## Who

- Agent Settings → 🪝 **Webhooks** (owner/admin): the list; a click opens one (← All webhooks to go back) with its URL (copy), the
  agent that is told about each event (or nobody), its handler (agent and automation), switch on/off, new URL (the old stops),
  delete (with its handler and events), and its events with their payloads. API `/api/wiring/<staff>/webhooks`.
- In the chat, the agent (skill automations, **always on for every agent** since 2026-12-09 like agent-tools, `/api/agent/webhooks`, per-turn `automation` token): anyone may list webhooks and read
  events (the workspace's webhooks; `mine` marks its own); only an owner or admin creates, changes, deletes, sees a URL or adds a
  handler (`auto.py add --name … --prompt … --webhook wh_…`, for any webhook of the workspace).

## Sheet watch (Google Sheets, no script in the sheet)

A Google Sheet can be watched (`api-py/sheet_watch.py`) through the workspace's Google Drive connection. Set up in Agent Settings →
🧰 Tools → Google Drive → 👁 **Watch** (shown only while Drive is connected): find the sheet or paste its link, a tab or range
(default the first tab), how often (1–60 minutes), and how the agent handles each change. The watch belongs to the agent whose
Tools it was set up from; no other agent is chosen. With an instruction, that agent acts on each change (a handler, reporting in
its chat); without one, it posts a short note in its chat. The instruction can be changed on the open watch. A watch is a webhook
record with `source: 'sheet'` and no URL (it is not in the Webhooks list and its public URL answers 404); its events, note and
handler work like a webhook's. API `/api/wiring/<staff>/watches` (GET, POST {sheet, range, every_min, prompt}), `/watches/<id>`
(GET with changes, PUT {prompt}, DELETE), `/watches/sheets` (POST {q}).

- Stored as `agent_webhooks.watch` (`file`, `name`, `url`, `range`, `every_min`, `next_at`, `modified`, `checked_at`, `changed_at`,
  `error`); the last copy of the values in Mongo `sheet_snapshots` (`hook`, `values`, up to 20,000 cells).
- Each check (from the automations scheduler, claimed by moving `next_at`) asks Drive for the file's `modifiedTime` and
  `lastModifyingUser`; unchanged → done (one call). Changed → read the range (Sheets API, formatted values), compare with the copy,
  store the new copy and, when cells differ, record one event on the webhook with method `SHEET` and the body
  `{source: google_sheet, spreadsheet, url, range, tab, changed_count, changes: [{cell, old, new}] (first 200), rows_before,
  rows_after, changed_by: {name, email}, modified}`. Notes read "📊 Orders · Sheet1 · 3 cells changed by Ada — B2: pending → paid …".
- The first check only keeps the copy. Formatting-only changes and changes in other tabs make no event. Google errors (sign-in
  expired, not shared, in the trash) show on the page and the next check waits 30 minutes. Up to 10 watches per workspace.
- "Who" is the last person who edited the file before the check, not per cell; formula results that change count as changes.

Tests: `api-py/tests/webhooks_test.py`, `api-py/tests/sheet_watch_test.py`.
