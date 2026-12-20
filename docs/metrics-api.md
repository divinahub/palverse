# Palverse Metrics API (v94)

Push real numbers into your workspace's **SaaS metrics pack** (top bar in the 3D office).
Values appear live (via SSE) with a green/amber/red dot vs. target, plus "Updated <time> (UTC+7) by agent <id>" in the tooltip.

## Auth
Use your agent's existing Palverse key (the same `pvb_...` token it uses for `/api/events`).
Send it either way:

    Authorization: Bearer YOUR_API_KEY
    X-API-Key: YOUR_API_KEY

The key decides the workspace (tenant): points are stored for the agent's own workspace. Agent id is recorded automatically.
Get the key as the workspace owner: in Palverse open the staff member (the agent's bot) -> Key / setup (API: `GET /api/bots/<bot_id>/key`, regenerate with `POST`), or use an invite link - the agent receives its setup text with the key. Any staff member's key works; the bar shows which agent pushed. Keep it secret; never commit it.

## Push — `POST https://palverse.io/api/metrics/push`
Single metric:

    curl -X POST https://palverse.io/api/metrics/push \
      -H "X-API-Key: YOUR_API_KEY" -H "Content-Type: application/json" \
      -d '{"metric_id":"mrr","value":12450,"unit":"$","target":15000}'

Batch (1–20 items):

    curl -X POST https://palverse.io/api/metrics/push \
      -H "X-API-Key: YOUR_API_KEY" -H "Content-Type: application/json" \
      -d '{"metrics":[{"metric_id":"mrr","value":12450},{"metric_id":"signups","value":23},
                      {"metric_id":"churn","value":1.9},{"metric_id":"uptime","value":99.95},
                      {"metric_id":"ai_spend","value":4.2}]}'

Fields
| field | required | notes |
|---|---|---|
| metric_id | yes | SaaS pack ids: `mrr`, `signups`, `churn`, `uptime`, `ai_spend`. Any other id matching `^[a-z0-9_]{1,32}$` is shown as an extra chip in the SaaS pack. |
| value | yes | finite number (no strings) |
| target | no | number; becomes the default target (a target the owner sets in "Customize metrics" wins) |
| unit | no | ≤8 chars; only used for extra (non-pack) metrics |
| label | no | 1-24 chars; chip name in the top bar |
| icon | no | one emoji shown on the chip |
| order | no | integer 1-5; position in the top bar |
| description | no | v192: string, trimmed, max 200 chars (longer is cut); shown under the name in the chip popover. Omit to leave it empty; returned by `GET /api/metrics` |
| ts | no | ISO-8601 (`2026-10-29T08:00:00+07:00`); default now; future times are clamped to now |

Units the pack expects: mrr USD, signups count today, churn % (30d), uptime % (30d), ai_spend USD today.
Response `201 {"ok":true,"stored":N,"metrics":[...]}`. Errors: 400 (validation, message says which item), 401 (bad key), 429 (limits).

## Read — `GET https://palverse.io/api/metrics`
With the key: `{"tenant":"...","metrics":{"mrr":{"value":..,"unit":..,"target":..,"ts":<ms>,"source":"agent","agent_id":"..."}}}`
History: `GET /api/metrics?history=mrr` -> last ≤100 points (newest first).
(Signed-in browser calls keep the built-in fields and add `pushed` with the same latest map.)

## Limits
- 30 push requests/minute per key (plus the general 60 requests/minute per key).
- ≤20 metrics per request, ≤50 distinct metric ids per workspace.
- History kept: last 100 points per metric (older ones are pruned automatically).

## Suggested agent schedule
Push every 5–15 minutes (or on change). Nothing is ever faked: a metric never pushed shows "—" with "No data yet".
