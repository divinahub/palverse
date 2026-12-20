# Calendar: automations and agents' events

☰ → 🧰 Tools → 📅 Calendar (owner or admin) is a month view of the whole workspace. Set 2026-12-15.

- **Automations** of every agent: past runs and planned times ([agent-automations.md](agent-automations.md)).
- **Events** agents add: a launch, a planned post, a deadline. Nothing runs at an event. All day (dates, the same for every viewer) or at
  a local time in a timezone; title, notes, up to 5 labels.
- Filters: agent, and label (or "Automations" only). They combine. Automations have no labels, so choosing a label hides them.

## Who can do what

- An agent adds, changes and deletes **its own** events with the always-on `automations` skill (`auto.py event-list | event-add |
  event-edit | event-delete`), in any of its chats and in automation runs. It sees its own events and the workspace's label names, never
  another agent's events. At most 1000 events per agent, 92 days each.
- An owner or admin sees all events and can delete one in the Calendar, also when its agent was removed.

## Code

`api-py/agent_calendar.py`, Mongo `agent_calendar_events`: `id` (`ev_…`), `tenant_id`, `staff`, `title`, `notes`, `labels`, `all_day`,
`start` / `end` (ms, for searching; all-day: UTC midnights, end exclusive), `start_text` / `end_text` / `tz` (as written), `by`.
Agent API: `/api/agent/automations/calendar[/<ev_id>]` (skill token, scope `automation`). Palverse: `GET /api/wiring/_/calendar?from=&to=`,
`DELETE /api/wiring/_/calendar/<ev_id>`. Frontend: `frontend/src/calendar.js`.

Deploy the API before the skill (`skills/deploy.sh`). Tests: `api-py/tests/agent_calendar_test.py`, `frontend/calendar.ui.mjs`.
