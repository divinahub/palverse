# Channels (v111 — real WhatsApp reader)

Per-staff outside channels (WhatsApp now; Facebook, YouTube later). Since v111 `/api/channels` is backed by **palverse-wa**, a small Node service using **Baileys** (WhatsApp Web multi-device protocol over a WebSocket — no browser). The v110 mock is still available for local development with `PV_CH_MOCK=1` (that is the only place `mock-scan` and `"sample": true` exist).

**Read-only.** The service has no code that sends messages, reactions or read receipts. It connects with `markOnlineOnConnect: false`, so it never shows as "online" (the library sends the passive "unavailable" presence). WhatsApp's protocol makes every linked device acknowledge incoming messages with a *delivery* receipt (with "inactive" type), which the library does automatically; *read* receipts (blue ticks) are never sent. Media is never downloaded: only text/caption plus the media type are stored.

## Who can do what
- Workspace owner/admin (cookie) or master token + `X-Tenant`: everything.
- Staff token: list/status of its own channel only; **403** on connect, disconnect, groups, follow and messages (for now).

## Endpoints (v111)
| Method | Path | Result |
|---|---|---|
| GET | `/api/channels` | `{sample:false, service, providers, warning, retention_days, staff[{staff,name,channels[{id,provider,status,health,phone(masked),last_sync,error}]}]}` |
| GET | `/api/channels/{staff}` · `/whatsapp` · `/whatsapp/status` | the channel; while waiting for a scan it includes `qr:{format:"svg",data}` (rotates ~20 s; the UI polls every 3 s) |
| POST | `/api/channels/{staff}/whatsapp/connect` `{"ack":true}` | starts a session, returns the first QR; 400 without ack, 409 if connected, 429 when 5 sessions are running |
| POST | `/api/channels/{staff}/whatsapp/cancel` | stop a not-yet-scanned session and delete its files |
| DELETE | `/api/channels/{staff}/whatsapp` | log the device out, delete the session files and the follow list |
| GET | `/api/channels/{staff}/whatsapp/groups[?refresh=1]` | `{last_sync, groups[{id (jid), kind: group\|channel, name, members, last_at, following}]}` |
| PUT | `/api/channels/{staff}/whatsapp/groups/{jid}/follow` `{"follow":bool}` | saved in `ch_follow`, pushed to palverse-wa |
| GET | `/api/channels/{staff}/whatsapp/groups/{jid}/messages[?limit=100]` | `{read_only:true, group, messages[{id,sender,ts,text,media}]}` from `ch_messages` |
| GET/PUT | `/api/channels/settings` `{"retention_days":1-365}` | message retention per workspace (default 30; TTL index on `expire_at`) |
| POST | `/api/channels/_ingest` | internal: palverse-wa pushes messages (Bearer = the wa token). Only followed chats are stored. |

Health values: `connected`, `qr` (waiting for scan), `starting`, `reconnecting`, `needs_rescan` (QR expired / replaced), `logged_out` (removed on the phone), `banned`.

**WhatsApp Channels (newsletters):** Baileys has no "list the channels I follow" call. Channels appear in the list once WhatsApp syncs them to the linked device (chat sync) or a post arrives; their names come from `newsletterMetadata`. For followed channels the service also fetches the latest posts every 15 minutes (`newsletterFetchMessages`, a read query). Groups are listed with `groupFetchAllParticipating`.

## palverse-wa service
- Container `palverse-wa` on `palverse`, port 8793, not published. `--memory 1.5g --memory-swap 1.5g --cpus 1 --pids-limit 300 --read-only --cap-drop ALL --security-opt no-new-privileges`, runs as uid 1000 (`node`).
- One WebSocket session per connected number, at most 5 (`WA_MAX_SESSIONS`). Every job (group list, channel fetch, push, logout) has a timeout (20 s / 10 s).
- Planned restart every 6 h (`WA_RESTART_H`) or when memory passes 1100 MB (`WA_RSS_MB`); Docker restarts it and registered sessions resume from their saved creds.
- Sessions: `$PV_HOME/palverse-wa/sessions/<tenant>__<staff>/` (dir 700, files 600). Never in git or logs.
- Messages from followed chats are buffered and pushed to `POST /api/channels/_ingest` every minute; the group list refreshes every 15 minutes.
- Secrets: `$PV_HOME/palverse-wa/secrets/token.txt` (uid 1000, 600) and `$PV_SECRETS/wa.json` `{"url":"http://palverse-wa:8793","token":"…"}` for palverse-web (read at start).
- Deploy: `bash the deploy script wa` (auto mode picks it up when `wa/service/` changes); `the deploy script status` shows the container and its /health.

## Risk
WhatsApp Web automation is against WhatsApp terms. Use spare numbers only; a number can be banned.

---

The v110 mock: every response carries `"sample": true` and returns sample data. Nothing connects to WhatsApp, no browser runs, and the QR is a fake SVG marked SAMPLE. Only Follow toggles are real; they are stored in Mongo `ch_follow`.

UI: staff popup → 📡 Channels (owner/admin, every workspace). The panel is tagged "Sample data".

## Auth (same as /api/mail)
- Signed-in workspace owner/admin (cookie): every staff in the workspace.
- Master token + `X-Tenant`: every staff in that workspace.
- Staff (bot) token: only its own channels.

## Endpoints
| Method | Path | Result |
|---|---|---|
| GET | `/api/channels` | `{sample, providers[{id,name,enabled,note}], warning, staff[{staff,name,channels[{id,provider,status,phone?,label?,connected_at?}]}]}` |
| GET | `/api/channels/{staff}` | `{staff, channels[]}` |
| GET | `/api/channels/{staff}/whatsapp` | the channel `{status: disconnected\|qr\|connected, phone, label, connected_at}` |
| POST | `/api/channels/{staff}/whatsapp/connect` `{"ack":true}` | `{status:"qr", qr:{format:"svg",data,expires_in}}`; 400 without ack, 409 if already connected |
| GET | `/api/channels/{staff}/whatsapp/status` | status, plus a fresh `qr` while waiting for the scan (poll it) |
| POST | `/api/channels/{staff}/whatsapp/mock-scan` | **mock only**: stands in for the phone scanning; goes away with the real service |
| GET | `/api/channels/{staff}/whatsapp/groups` | `{groups[{id,kind:group\|channel,name,members,last_at,following}]}` |
| PUT | `/api/channels/{staff}/whatsapp/groups/{gid}/follow` `{"follow":bool}` | `{group, following}` (saved in `ch_follow`) |
| GET | `/api/channels/{staff}/whatsapp/groups/{gid}/messages` | `{read_only:true, group, messages[{id,sender,ts,text}]}` |
| DELETE | `/api/channels/{staff}/whatsapp` | `{status:"disconnected"}` |

Times are epoch ms. Read-only by design: there is no send endpoint.

## v110 mock notes (historical)

### Originally planned design
- **A separate, contained browser service** (its own container, like palverse-insights): one shared headless browser, **one browser context per connected number**.
- **Caps:** at most N open pages, a container memory limit, a per-job timeout, and a periodic browser restart.
- **Sessions:** WhatsApp Web session files live in a mounted volume, one directory per number, mode 600, never in git or logs. Disconnecting deletes that directory and logs the device out.
- **Flow:** palverse calls the service to start a login → it returns the QR (same shape as `qr` above) → status polling → connected. The service then lists groups and channels and **polls only the followed ones**, pushing new messages into palverse through the API (stored per tenant/staff). The UI reads them from palverse, never from the browser directly.
- **Read-only:** the service never sends, reacts or marks as read.
- **Risk:** WhatsApp Web automation is against WhatsApp terms. Use spare numbers only; a number can get banned.
- The mock's `mock-scan` route goes away; the other routes and shapes stay.

## v112 — linking fix + pairing code
- Root cause of "Couldn't link device / check your connection": since late July 2026 WhatsApp sends `<notification type="companion_reg_refresh">` after a QR scan; stock Baileys 7.0.0-rc14 ignores it, so the QR advertises a retired adv secret and `pair-success` never arrives (Baileys issue #2737, fix PR #2765, not yet released). `wa/service/patch-baileys.mjs` backports that fix onto the compiled lib at image build (build fails if the patterns change), plus the pre-pairing ack fix and the #2602 guard for pairing codes.
- Also: live WA Web version via `fetchLatestWaWebVersion` (#2679), browser `Browsers.macOS('Chrome')`, immediate reconnect on 515 restartRequired, info logs of connection states (never QR/keys/creds/text).
- Pairing code: `POST /api/channels/<staff>/whatsapp/pair {"ack": true, "phone": "+84..."}` (owner/admin) → `pairing_code` (XXXX-XXXX). Enter it on the phone under Linked devices → Link a device → Link with phone number instead.

## v114: WhatsApp groups in Customer Insights
Insights → Sources → "WhatsApp groups" lists groups followed in 📡 Channels. Ticking one creates an Insights source (kind `whatsapp`, target = group jid, `staff`).
Every in_round (2 min) `in_wa_pull` copies NEW ch_messages (ts > tick time; no backfill) into ins_signals with ext `wa:<group>:<msgid>` (idempotent).
Skipped: own number (`from_me`), text under 15 chars (incl. media without caption). Cap 50 per group per 24 h; shares the 600/day AI sort budget.
Author = hash of sender id (`sender_h`, never the number); `who` = initials only. Signal text expires at min(30 days, profile retention) via `expire_at`.
API: GET/PUT /api/ins/wa (owner/admin). Read-only: nothing is sent to WhatsApp.

## v116: Telegram personal account (real, read-only)
Logs in as a staff member's **personal Telegram account** (MTProto user session via Telethon, the same login Telegram Web/Desktop
uses). No bot, no browser. Shows up on the phone under Settings → Devices as "Palverse reader", where it can be ended any time.

- Service: container `palverse-tg` (`tg/service/server.py`), network `palverse`, port 8794 not published; 512 MB, 1 CPU,
  pids 100, read-only rootfs, cap_drop ALL, no-new-privileges, uid 1000; max 5 sessions. Sessions: `$PV_HOME/palverse-tg/sessions/<tenant>__<staff>/` (700/600).
- Reads **groups and channels only** (private chats ignored), **only new messages** in chats you Follow (no history import),
  pushes them to `/api/channels/_ingest` (provider `telegram`, chat ids `tg:<id>`, sender stored as a hash `sender_h`, same retention/`expire_at`).
  There is no send code path. Not used by Customer Insights yet.
- Login: QR (Telegram → Settings → Devices → Link Desktop Device) or phone number + code; 2FA cloud password is a one-time field,
  passed straight to Telegram, never stored or logged.
- Owner/admin only; same "I understand" tick.

### Endpoints (`/api/channels/<staff>/telegram`)
`GET` / `GET status` · `POST connect/qr {ack:true}` · `POST connect/phone {ack:true, phone}` · `POST code {code}` · `POST password {password}`
· `POST cancel` · `GET chats[?refresh=1]` · `PUT chats/<tg:id>/follow {follow}` · `GET chats/<tg:id>/messages` · `DELETE` (logs out on Telegram, deletes the session).

### Telegram setup
1. Secrets created by the production operator: `$PV_HOME/palverse-tg/secrets/token.txt` (random token, uid 1000, 600) and `$PV_SECRETS/tg.json`
   `{"url": "http://palverse-tg:8794", "token": "<same token>"}`. Deploy: `the deploy script tg` then `api`.
2. API keys (the operator): log in at https://my.telegram.org → API development tools → create an app; then on the server create
   `$PV_SECRETS/telegram-api.env` (mode 600) with two lines:
   ```
   TG_API_ID=<your api_id>
   TG_API_HASH=<your api_hash from my.telegram.org>
   ```
   No restart needed: palverse-web reads the file on each request and hands the keys to palverse-tg (memory only) within ~60 s.
   Until the file exists the UI shows "API keys not set".

## Zalo (v123) — palverse-zalo

Per-staff **personal Zalo account**, logged in by QR scan like Zalo Web. Service `palverse-zalo` (`zalo/service/`, Node 20 + **zca-js 2.2.0, pinned**). No browser.

- **Unofficial**: zca-js imitates Zalo Web. Its README warns the account may be locked or banned. Use a **spare, established** account, never the main business one. Endpoints can break when Zalo changes Zalo Web.
- **Read-only**: the service never calls send / reaction / seen / typing APIs. Groups only (private/user threads are dropped in the handler), followed groups only, new messages only (no history import).
- **One web listener per account**: opening Zalo Web/PC on the same account closes Palverse's listener → status `needs_reconnect` → press *Connect again* (new QR).
- Container: `--memory 512m --cpus 1 --read-only --pids-limit 100 --cap-drop ALL`, user 1000, internal port 8795 on `palverse`, max 5 sessions. Unfinished QR logins are stopped after 6 min; nothing half-logged-in stays on disk.
- Login data: `$PV_HOME/palverse-zalo/sessions/<key>/creds.json` (0600, dir 0700). Never logged or returned. Disconnect deletes it.
- Secrets: `$PV_HOME/palverse-zalo/secrets/token.txt` (service token) and `$PV_SECRETS/zalo.json` `{"url": "http://palverse-zalo:8795", "token": "..."}` (0600).
- Messages → `POST /api/channels/_ingest` with the Zalo token → `ch_messages` (provider `zalo`, chat `zl:<groupId>`, `sender_h` hash, `expire_at` = retention).
- palverse-web: `/api/channels/<staff>/zalo` — `GET status`, `POST connect/qr {ack:true}`, `POST cancel`, `GET chats[?refresh=1]`, `PUT chats/<zl:id>/follow {follow}`, `GET chats/<zl:id>/messages`, `DELETE`. Owner/admin only.
- Insights: `GET/PUT /api/ins/zalo` (tick list in Sources), signal ext `zl:<groupId>:<msgId>`, same skip rules (own account, <15 chars), 50/day per group, shared 600/day sort budget. Channel filter `ch=zalo`.
- Deploy: `the deploy script zalo`.

## Facebook groups — palverse-fb
Per-staff **personal Facebook account**, read-only, **groups only**. Service `palverse-fb` (`fb/service/`, Python + Playwright Chromium). 

- **Against Meta's terms** (no Groups API since Apr 2024; Terms 3.2 / Automated Data Collection Terms). Expect checkpoints, feature blocks or a disabled account; datacenter IPs make it more likely. Use a **spare** account only. For market research testing.
- **Login = cookies, never a password**: the owner logs in to the spare account in their own Chrome and pastes the `c_user` and `xs` (optional `datr`) cookie values in Staff → 📡 Channels → Facebook. They seed a persistent profile in `$PV_HOME/palverse-fb/sessions/<key>/profile`; `cookies.json` (0600). Never logged or returned. If the first check lands on a login/checkpoint page the cookies are deleted again. Disconnect deletes the whole session folder.
- **Read-only**: never posts, comments, reacts, joins groups, or opens Messenger/profile/news feed. Only clicks "See more" to expand post text. Images, video and fonts are not loaded.
- **What it reads**: the joined-groups list (on connect, ↻, and daily); followed groups (max 10) every ~3 h with random pauses, newest first, up to 25 new posts per group per visit. Post text = Facebook's story-message block, else the `div[dir=auto]` text that belongs to the post's own `[role=article]` (comments are nested articles and are skipped). Post id from the `/groups/<g>/posts|permalink/<id>` link; time = first seen (Facebook's post times are not read).
- Checkpoint or login page → status `needs_reconnect`, reading stops until new cookies are pasted.
- Posts → `POST /api/channels/_ingest` with the Facebook token → `ch_messages` (provider `facebook`, chat `fb:<group>`, `sender_h` hash, `expire_at` = retention).
- palverse-web: `/api/channels/<staff>/facebook` — `GET status`, `POST connect {ack:true, c_user, xs, datr?}`, `GET chats[?refresh=1]`, `PUT chats/<fb:id>/follow {follow, name}`, `GET chats/<fb:id>/messages`, `DELETE`. Owner/admin only.
- Insights: `GET/PUT /api/ins/fb` (tick list in Sources), signal ext `fb:<group>:<postId>`, same skip rules as Zalo (<15 chars), 50/day per group, shared 600/day sort budget. Channel filter `ch=facebook`.
- Container: `--memory 1536m --cpus 1 --read-only --tmpfs /tmp --shm-size 512m --cap-drop ALL`, user 1000, port 8796 on `palverse`, max 3 sessions, one browser at a time.
- Tests (no Facebook needed): `pytest -q fb/service/tests`.

### Facebook setup (once, on the server)
```bash
install -d -m 700 -o 1000 -g 1000 $PV_HOME/palverse-fb/secrets   # the container runs as uid 1000
head -c 32 /dev/urandom | base64 | tr -d '=+/\n' > $PV_HOME/palverse-fb/secrets/token.txt && chmod 600 $PV_HOME/palverse-fb/secrets/token.txt && chown 1000:1000 $PV_HOME/palverse-fb/secrets/token.txt
printf '{"url": "http://palverse-fb:8796", "token": "%s"}\n' "$(cat $PV_HOME/palverse-fb/secrets/token.txt)" > $PV_SECRETS/facebook.json && chmod 600 $PV_SECRETS/facebook.json
```
Then `the deploy script fb` and `the deploy script api` (palverse-web reads `facebook.json` at start).

## Telegram bots — sending (v126, real)
Staff Channels → Send → 🤖 Telegram bots. palverse-web calls the Bot API directly (getMe, getWebhookInfo, getUpdates, sendMessage); no new service.
- Token pasted once, checked with getMe, stored only in `$PV_SECRETS/tgbots.json` (0600, bind-mounted rw at `/tgbots.json`), keyed `<tenant>/<staff>` → bot id. Never returned (UI shows @username + `<botid>:••••`), never logged. Up to 5 bots per staff.
- Owner/admin only. Every send needs `{"confirm": true}`; the UI shows a confirm dialog with chat title, type and id.
- Targets ("Where to send"), merged: chats the bot has seen (↻ Refresh → getUpdates for my_chat_member / message / channel_post → `ch_bot_chats`: chat id, title, type, bot status; read-only, never replies; skipped if the bot has a webhook set by another app), groups/channels from the staff's connected personal Telegram (palverse-tg ids are already Bot API ids, e.g. -100…; marked "bot not in this chat yet" until the bot is seen there), and hand-saved chat IDs (`ch_send_chats`).
- Audit `ch_send_log`: at, by, bot, chat, label, title, type, ok, error, message_id, length, text_sha256 (no text).
- Limits: 1 msg/s per chat, 20/min per group, 30/s global; Telegram 429 retry_after is honoured per chat. Plain errors for bad token, blocked/never started, bot not in group, chat not found.
- API: `GET /api/channels/<staff>/tgbots`, `POST …/bots {token}`, `POST …/bots/<id>/refresh`, `DELETE …/bots/<id>`, `POST …/chats {label, chat_id}`, `DELETE …/chats/<id>`, `POST …/send {confirm, bot, chat_id, text}`.

## Links in message text (v129)
- Shared: `frontend/src/linkify.js`, applied by `clamp.js` to every `.cl5` message body (Insights inbox/evidence, Telegram, WhatsApp, Zalo, Facebook, YouTube text), so channels need no per-view code.
- http/https only (`URL` parsed, other schemes ignored). Bare links only if `www.` or domain+path with a known TLD (e.g. `example.com/x`); `file.txt`, emails, numbers stay plain.
- Trailing punctuation (`.,;:!?…)"'` etc.) is trimmed; balanced `)` kept. CJK punctuation/characters end a URL.
- Built with DOM text nodes + `<a target=_blank rel="noopener noreferrer" class=pvl>` — message text is never inserted as HTML. Colour `var(--pv-link)`; 5-line clamp / Show more unchanged; link clicks don't toggle the row.
