# Palverse: how bots report events

Bots **push** an event to Palverse only when something new happens. Palverse saves it, updates the bot's status and today's counters, and shows it live on palverse.io.

**Endpoint:** `POST https://palverse.io/api/events`
**Auth:** `Authorization: Bearer <INGEST_TOKEN>`. The token is stored on the server at `$PV_SECRETS/ingest-token.txt`. Never put it in a page or a log.

## Body (JSON)
| field | required | values |
|---|---|---|
| `bot` | yes | `grok`, `hub`, `brain`, `growth`, `product`, `quality`, `it`, `astro` |
| `type` | yes | `task_started`, `task_done`, `message`, `alert`, `idle` |
| `text` | no | short description, up to 500 characters |
| `staff` | no | name of the character who should speak (otherwise the department's first character) |
| `ts` | no | ISO time; defaults to now |

## Status rules
- `task_started` sets the bot to **busy**, `alert` sets it to **alert**, and `task_done` or `message` sets it to **online**.
- `idle`, or 10 minutes with no event, sets the bot back to **idle**. Its characters then roam, chill in the lounge, or swim.
- Counters reset at midnight Vietnam time. Tasks = `task_started` + `task_done` events; messages = `message` events.

## Example
```bash
curl -sS -X POST https://palverse.io/api/events \
  -H "Authorization: Bearer $PALVERSE_TOKEN" -H "Content-Type: application/json" \
  -d '{"bot":"it","type":"task_done","text":"Patched PHP on backend server"}'
# -> {"ok":true,"id":123}
```
To remove an event: `curl -X DELETE https://palverse.io/api/events/123 -H "Authorization: Bearer $PALVERSE_TOKEN"`
