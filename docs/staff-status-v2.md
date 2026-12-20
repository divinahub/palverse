# Staff execution status

The server's `bots[].work` in `/api/activity` and activity SSE is authoritative. Character movement, chat messages, assigned/Open issues, and daily counters never establish work status.

`work` contains `state`, `label`, `task` (ID, attempt ID, summary, start/update timestamps), `active_count`, `stale_count`, `last_update`, `connection`, and an optional `reason`. Times are milliseconds. The older `status` field keeps `busy`, `alert`, and `inactive` aliases for Working, Failed, and Not connected; other states use lowercase names.

## Rules

- Not connected: no configured agent connection.
- Working: at least one running task with a fresh scoped report.
- Waiting: a fresh task explicitly paused for input, approval, or a dependency, with no fresh working task.
- Queued: accepted work awaiting execution, with no fresh working/waiting task.
- Unknown: an active attempt has not reported in 90 seconds, or a legacy agent has not supplied execution evidence. A healthy general heartbeat cannot refresh an individual task.
- Offline: no active task and the connection heartbeat has expired.
- Failed: no active task and the latest attempt failed. The connection is shown independently.
- Idle: fresh connection, explicit availability or completed work, and no active attempt.

A fresh task takes precedence over a stale one; stale counts remain visible. Completing one task does not finish others. A new attempt supersedes older attempts of the same task. Finished attempts cannot restart. Delayed reports and duplicate starts cannot resurrect them. State is persisted in MongoDB, so API restarts cannot silently convert unfinished work to Idle.

## External agents

Send `POST /api/events` with the existing bot token:

```json
{"type":"task_started","task_id":"issue-34","attempt_id":"attempt-1","text":"Updating the website · #34"}
```

While running, queued, or waiting, send a scoped heartbeat every 25 seconds:

```json
{"type":"heartbeat","task_id":"issue-34","attempt_id":"attempt-1"}
```

Report `task_progress`, `task_waiting`, `task_done`, or `task_failed` with the same IDs and a short summary. Resume a waiting task with `task_progress`. Retry using a **new** `attempt_id`. `task_queued`, `task_progress`, `task_waiting`, and `task_failed` require both IDs; legacy started/done reports without IDs remain accepted but do not prove execution.

When available, report `idle`, then send general heartbeats every 25 seconds. A general heartbeat alone does not prove Idle. Messages and alerts remain feed entries. Heartbeats update execution/connectivity without adding noise to the feed. Stay within the existing combined 60 requests/minute/token limit.

Connection freshness uses server receipt time. Execution ordering uses event time and server event IDs; task leases use receipt time. A delayed report older than the current task report is ignored.

Full schema: `/api/protocol.json`; copyable agent setup includes these instructions.

## Built-in agents

- Website Builder follows actual builder job observations: queued, running/publishing, done, failed. Successful polls renew task evidence; lost polling produces Unknown. The latest completed/failed job is restored when upgrading existing installations.
- Iris tracks collection, channel synchronization, and Inbox analysis operations through their complete execution, including local writes. Each retry has a separate attempt and a heartbeat while awaiting work. Handled service failures and exceptions mark the attempt Failed.
- A background health monitor checks built-in services every 25 seconds. Service health proves availability, not running work. Local development with `PV_WORKERS=0` does not run workers or generate those heartbeats.

## UI and rollout

The staff list, character popup, and department summaries use backend work evidence. Idle characters may wander; Working characters return to their desks. Walking, snacks, coffee, and simulated inspections are animation only. The small presence dot refers to a staff manager viewing the workspace, not agent connectivity.

Rebuild/deploy the API and frontend together. The API Dockerfile and deploy script include `staff_status.py`; startup creates task indexes. Existing external agents may show Unknown until their reporting integration adopts this protocol. Do not fabricate a working status during migration.

Run isolated checks without production writes:

```sh
python3 api-py/tests/staff_status_test.py
python3 api-py/tests/staff_execution_test.py
```
