# Staff mailboxes (v105)

Each staff member can have a real mailbox. Palverse reads it over IMAP, saves drafts, and (v106) sends over SMTP SSL 465.

**Who can send (v106):** a logged-in workspace owner, from the UI (Send → confirm dialog). Staff tokens and the master token get 403 "agent sending disabled until owner approves" unless the mailbox has `"agent_send_enabled": true` in `mailboxes.json` (false for Alex; turning it on needs the platform owner's approval). This replaces v105's `send_enabled`.
**Safety:** addresses validated, max 20 recipients, 30 sends/hour per mailbox (429), every attempt logged in Mongo `mail_sends` (tenant, staff, by, to, subject, message_id, at, ok; never bodies). After sending, a copy is appended to Sent (`INBOX.Sent`) and the source draft is deleted. Unit test with mocked SMTP: `api-py/tests/mail_send_test.py`.

Example: Alex · Strategy (`brain`, tenant `palverse`) → company@example.org on an IMAP provider (e.g. imap.example.org:993 SSL).

## Endpoints
Auth: a logged-in workspace owner (cookie), the master token (+ `X-Tenant`), or a staff token (`Authorization: Bearer pvb_…` / `X-API-Key`). A staff token can reach only its own mailbox.
Agents with the `email` skill ([agent-skills.md](agent-skills.md)) use a per-turn skill token (`pvs_…`, minted by Palverse for that staff, `mail` scope only), which is treated like that staff's token here.

| Method | Path | |
|---|---|---|
| GET | `/api/mail` | mailboxes in the workspace (staff, name, address, agent_send_enabled) |
| GET | `/api/mail/<staff>/folders` | folder names and the Drafts folder |
| GET | `/api/mail/<staff>/messages?folder=INBOX&page=1&size=20&unread=1` | newest first; uid, from, to, subject, date, unread, size |
| GET | `/api/mail/<staff>/messages/<uid>?folder=INBOX&mark=1` | text, sanitized html (no scripts/styles/images), attachment names only; `mark=1` marks it read |
| POST | `/api/mail/<staff>/messages/<uid>/read` | `{"seen": true\|false, "folder": "INBOX"}` |
| POST | `/api/mail/<staff>/drafts` | `{"to","cc","subject","body"}` → IMAP APPEND to Drafts, returns uid |
| DELETE | `/api/mail/<staff>/drafts/<uid>` | delete a draft (Drafts folder only) |
| POST | `/api/mail/<staff>/send` | `{"to","cc","bcc","subject","body","html"?,"reply_to_uid"?,"reply_folder"?,"draft_uid"?}` → 201 `{message_id,to,saved_to_sent,draft_deleted}`; 400 bad input, 403 agent send off, 429 rate limit |

UI: menu → 🧰 Tools → **✉️ Mailbox** (workspace owner only, shown once a mailbox is connected): all mailboxes together or one of them, inbox list, message view, draft composer (To/Cc/Bcc) with **Send…** (confirm dialog showing From/To/Cc/Subject) and a **↻** reload; the inbox also refreshes every 60 s while open.

## Add a mailbox for another staff as a production operator
1. `install -m 600 /dev/null $PV_SECRETS/mail/<file>.env` and write `MAIL_USER=…` and `MAIL_PASS=…` into it with an editor (never paste the password in chat, never commit it).
2. Add the mapping to `$PV_SECRETS/mail/mailboxes.json` (mode 600):
   `{"<tenant>": {"<bot id>": {"file": "<file>", "address": "x@domain", "name": "Name · Role", "imap": "imap.hostinger.com", "agent_send_enabled": false}}}`
   Or add it to `MAIL_DEF` in `api-py/app.py` and deploy.
3. The mapping file is read on each request, so no restart is needed. Check: `GET /api/mail` lists it.

## v107: sender settings and message check
**Settings** (Mongo `mail_settings`, one per tenant+staff): `from_name` (the From display name) and `signature` (plain text appended to every send if not already in the body).
- `GET /api/mail/<staff>/settings` → `{from_name, signature, saved, name_ok, reasons, suggestion}` (default name = staff name).
- `PUT /api/mail/<staff>/settings` `{from_name, signature}` → 400 with `reasons` + `suggestion` if the name fails. Owner, master token, or the mailbox's own staff token.
- Sender-name rule (server `mail_name_check`, mirrored live in the UI): not empty, ≤ 40 chars, letters (incl. Vietnamese) and spaces only plus `. ' & -` between words, not ALL CAPS, no repeated punctuation, no spammy words (free, winner, urgent, boss, $, …), no email address/URL. Suggestion: first word of the staff name + "from" + company, e.g. "Alex from Contoso".
- **Enforced on send:** if the current name fails, `POST /send` returns **409 "sender name needs changing"** (with reasons and suggestion) before any SMTP; the UI opens ⚙︎ Settings with the suggestion prefilled.

**Check message** (optional): `POST /api/mail/<staff>/check` `{subject, body, ai?: true}` → `{verdict, rules: [{ok, check, tip}], ai: {verdict, fixes, rewrite} | null, ai_available, name_ok}`. Rules: subject present/length/caps/!!!/$$$/spam words; body ≥ 20 words, greeting, sign-off, not link-only, ≤ 3 links, no URL shorteners, not ALL CAPS, spam words; sender name. AI review uses `/secrets/anthropic-key.txt` (a 600 copy of the Insights key; model `MAIL_AI_MODEL`, default claude-opus-5-5); without a key it is rules only. Same auth as other mail endpoints, so agents can use it.

UI: ⚙︎ Settings in the mailbox header (name with live ✓/✗, suggestion, signature, Save); **Check message** in the composer shows ✓/⚠️ inline and an AI rewrite with **Use this**.
