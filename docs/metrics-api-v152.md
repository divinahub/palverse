# Key metrics in the top bar (v152 design; implemented in v153)

Mock: `?mock=152` (sample chips), `?mock=152&empty=1` (+ guide). Frontend: `site/assets/metrics-mock152.js`.

## Already exists (v94, api-py/app.py ~L2476)
- `POST /api/metrics/push` — Bearer/X-API-Key (bot key or master key via `token_auth`), 1..20 items `{metric_id,value,unit,target,ts}`,
  stored in Mongo `metric_points` (last 100 points per metric, max 50 ids/tenant), 30 pushes/min/key, broadcasts `metrics` SSE.
- `GET /api/metrics` returns latest per metric under `pushed`.

## Real version (proposal: extend, don't add a new store)
- Accept optional `label` (≤24 chars, control chars stripped), `icon` (1 emoji, ≤8 bytes) and `order` (1–5) on push; store on the point.
- Top bar shows pushed metrics with `order` 1–5 (else 5 most recently updated) as chips; fit to one line, drop overflow.
- Chip popover uses label/value/unit/ts; `?history=<id>` already gives a sparkline later.
- `DELETE /api/metrics/<id>` (owner/admin session) to remove a chip.
- Keys: no workspace-wide key today, only per-bot keys (`enc_key`/`dec_key`) + master. Add a per-workspace `pv_live_…`
  key scoped to metrics push, stored encrypted like bot keys; `GET /api/metrics/key` + `POST /api/metrics/key/rotate`
  owner/admin only. Guide fills the key only for owner/admin; members see it with `<YOUR_KEY>`.

## Per-tenant rule (2 Nov)
- Tenant `palverse` (the Palverse workspace itself) keeps the Ses/Wk quota chips unchanged and shows no metrics chips.
- Every other tenant shows its pushed metrics chips (or the ＋ guide when none) in that top-bar spot instead.
- Mock: `?mock=152` follows the current tenant from `/api/me`; preview with `&tenant=other` or `&tenant=palverse`; `&empty=1` for the ＋ state.

## v153 (live)
- Push: `POST /api/metrics/push` also takes `label` (1-24), `icon` (one emoji), `order` (1-5). Auth: bot key, master, or workspace key `pv_live_…`.
- Workspace key: Mongo `metric_keys {tenant_id, hash(sha256), enc(AES-GCM, bot-key-enc.key), created}`; created lazily on first
  `GET /api/metrics/key`; `POST /api/metrics/key/rotate` (old key dies at once). Owner/admin session only; not for tenant `palverse`.
  The key can only `POST /api/metrics/push` (403 on `GET /api/metrics`, 401 elsewhere).
- `DELETE /api/metrics/<metric_id>` owner/admin session; removes all points; broadcasts `metrics`.
- UI `frontend/src/keymetrics.js`: chips (order 1-5, else 5 newest) right of the logo, one line, overflow dropped; ＋ guide with
  real key for owner/admin, `<YOUR_KEY>` for members; chip popover with Remove for owner/admin; live refresh on SSE `metrics`.
  Tenant `palverse` keeps Ses/Wk and shows no metrics. Mock flag removed.

## v192
- Push accepts optional `description` (string, control chars stripped, trimmed, cut to 200 chars; non-string = 400). Stored on the point,
  returned in `GET /api/metrics` latest values, rendered under the metric name in the chip popover (small muted, wraps).
  Each push stores its own description, so a metric must be re-pushed with `description` for it to show.
