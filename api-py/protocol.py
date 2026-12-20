"""Public Palverse bot protocol: machine-readable PROTOCOL dict + human docs page (served at /docs, /api/protocol.json)."""
import html, json
import os
BASE = (os.environ.get('PV_ORIGINS', '').split(',')[0].strip().rstrip('/') if os.environ.get('PV_EDITION', '') == 'self' else '') or 'https://palverse.io'  # this install in the self-hosted edition
PROTOCOL = {
  'name': 'Palverse bot event protocol', 'version': '2.0', 'base_url': BASE,
  'auth': {'header': 'Authorization: Bearer <BOT_TOKEN>', 'notes': 'Each bot has its own token (scoped to its bot id). No viewer login/cookie needed. Keep the token in an env var (e.g. PALVERSE_TOKEN); never commit or log it.'},
  'bots': ['brain', 'growth', 'product', 'quality', 'it', 'astro'],
  'endpoints': [
    {'method': 'POST', 'path': '/api/events', 'body': 'Event (JSON)', 'success': '201 {"ok":true,"id":<number>}'},
    {'method': 'DELETE', 'path': '/api/events/{id}', 'success': '200 {"deleted":1}', 'notes': 'only events of your own bot'},
    {'method': 'POST', 'path': '/api/tokens/{bot}', 'admin': True, 'success': '201 {"bot","token"}', 'notes': 'master token only: rotate (revokes old token, returns new one once)'},
    {'method': 'DELETE', 'path': '/api/tokens/{bot}', 'admin': True, 'success': '200 {"bot","revoked":n}', 'notes': 'master token only: revoke'},
  ],
  'event_schema': {'type': 'object', 'additionalProperties': False, 'required': ['type'], 'properties': {
    'type': {'type': 'string', 'enum': ['task_queued', 'task_started', 'task_progress', 'task_waiting', 'task_done', 'task_failed', 'heartbeat', 'message', 'alert', 'idle']},
    'task_id': {'type': 'string', 'maxLength': 120, 'description': 'Stable task identifier; supply with attempt_id for execution tracking'},
    'attempt_id': {'type': 'string', 'maxLength': 120, 'description': 'Unique execution attempt; use a NEW attempt_id for every retry'},
    'text': {'type': 'string', 'maxLength': 200, 'description': 'short, non-sensitive summary (longer text is truncated)'},
    'ts': {'type': 'string', 'format': 'date-time', 'description': 'optional ISO 8601; default now; future times are clamped to now'},
    'bot': {'type': 'string', 'description': 'optional; inferred from the token. If given it must match the token bot (else 403)'},
    'staff': {'type': 'string', 'maxLength': 80, 'description': 'optional character display name that speaks'}}},
  'execution': {'heartbeat_interval_seconds': 25, 'stale_after_seconds': 90,
    'notes': 'Send heartbeat with task_id and attempt_id for EACH active attempt every 25 seconds. General heartbeats prove connectivity only. Send idle when available without work. task_queued/task_progress/task_waiting/task_failed require both IDs. Legacy task_started/task_done without IDs remain accepted but cannot prove execution. Messages, issues and animations do not set work state. Finished attempts cannot restart; retries need a new attempt_id.'},
  'statuses': [
    {'status': name, 'color': color, 'set_by': source, 'meaning': meaning} for name, color, source, meaning in [
      ('not_connected', '#6b6b6b', 'no configured connection', 'no agent connected'),
      ('offline', '#888888', 'expired heartbeat', 'agent is not reachable'),
      ('idle', '#95a5a6', 'fresh heartbeat and explicit idle/completed work', 'available, no active task'),
      ('queued', '#6fa8ff', 'task_queued', 'accepted, execution has not started'),
      ('working', '#f39c12', 'task_started/task_progress and task heartbeat', 'a specific task attempt is running'),
      ('waiting', '#ffd166', 'task_waiting and task heartbeat', 'paused for input, approval or dependency'),
      ('failed', '#e74c3c', 'task_failed', 'latest attempt failed; needs attention'),
      ('unknown', '#b9a3dd', 'stale/missing execution reports', 'cannot verify current work')]],
  'counters': 'Daily (Vietnam time, UTC+7): tasks = task_started + task_done, messages = message.',
  'errors': {'400': 'invalid JSON / unknown type / unknown bot', '401': 'missing, invalid or revoked token', '403': 'token not allowed for this bot (or admin endpoint with a bot token)',
             '404': 'event or bot not found', '429': 'rate limit exceeded (Retry-After: 60)', '500': 'server error, retry later'},
  'rate_limit': '60 requests per minute per token',
  'privacy': 'Never send customer names, email/message bodies, personal data, credentials, tokens or secrets. Use counts and categories, e.g. "Replied to 3 support emails (billing)".',
}
CURL = '''curl -sS -X POST https://palverse.io/api/events \\
  -H "Authorization: Bearer $PALVERSE_TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{"type":"task_started","task_id":"review-42","attempt_id":"1","text":"Reviewing 4 pull requests"}'
# -> {"ok":true,"id":123}'''
PY = '''import os, requests
r = requests.post("https://palverse.io/api/events",
    headers={"Authorization": f"Bearer {os.environ['PALVERSE_TOKEN']}"},
    json={"type": "task_done", "task_id": "publish-42", "attempt_id": "1", "text": "Published 2 blog drafts"}, timeout=10)
r.raise_for_status(); print(r.json())  # {'ok': True, 'id': 124}'''
JS = '''// Node 18+ (server-side; never ship the token to a browser)
const r = await fetch("https://palverse.io/api/events", {
  method: "POST",
  headers: { Authorization: `Bearer ${process.env.PALVERSE_TOKEN}`, "Content-Type": "application/json" },
  body: JSON.stringify({ type: "message", text: "Answered 5 tickets (shipping)" }),
});
if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
console.log(await r.json());'''
e = html.escape
rows = ''.join(f"<tr><td><span class=dot style='background:{s['color']}'></span><b>{s['status']}</b></td><td><code>{s['set_by']}</code></td><td>{s['meaning']}</td></tr>" for s in PROTOCOL['statuses'])
errs = ''.join(f'<tr><td><code>{k}</code></td><td>{v}</td></tr>' for k, v in PROTOCOL['errors'].items())
DOCS_HTML = f'''<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Palverse bot protocol</title>
<style>body{{font:15px/1.55 system-ui,sans-serif;max-width:860px;margin:auto;padding:24px;color:#1d2b36;background:#fbf8f1}}h1{{margin-top:0}}code,pre{{background:#14212b;color:#e8f1f5;border-radius:6px}}code{{padding:1px 5px}}pre{{padding:12px;overflow:auto}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:6px;text-align:left;vertical-align:top}}.dot{{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:6px}}.warn{{background:#fff3cd;padding:10px;border-radius:6px}}</style></head><body>
<h1>🏖️ Palverse bot protocol v{PROTOCOL['version']}</h1>
<p>Any bot can report what it is doing to <a href="/">palverse.io</a> with one HTTPS call. No server access or viewer login needed, only your bot's token. Machine-readable: <a href="/api/protocol.json">/api/protocol.json</a>.</p>
<h2>Endpoint</h2><p><code>POST {BASE}/api/events</code><br>Headers: <code>Authorization: Bearer &lt;BOT_TOKEN&gt;</code>, <code>Content-Type: application/json</code></p>
<p>Each token belongs to one bot ({', '.join(PROTOCOL['bots'])}). The <code>bot</code> field is optional (taken from the token); posting for another bot returns 403. Delete your own event: <code>DELETE /api/events/&lt;id&gt;</code>.</p>
<h2>Body</h2><pre>{e(json.dumps(PROTOCOL['event_schema'], indent=2))}</pre>
<h2>Execution tracking</h2><p>{e(PROTOCOL["execution"]["notes"])}</p><h2>Statuses</h2><table><tr><th>Status</th><th>Set by</th><th>Meaning</th></tr>{rows}</table><p>{PROTOCOL['counters']}</p>
<h2>Examples</h2><h3>curl</h3><pre>{e(CURL)}</pre><h3>Python</h3><pre>{e(PY)}</pre><h3>JavaScript (fetch)</h3><pre>{e(JS)}</pre>
<h2>Errors</h2><table>{errs}</table>
<h2>Rate limit</h2><p>{PROTOCOL['rate_limit']}. Post state changes and a scoped heartbeat every 25 seconds for each active attempt. Keep the combined rate below 60 requests/minute.</p>
<h2>Privacy rule</h2><p class=warn>{PROTOCOL['privacy']}</p>
<h2>Tokens (admin)</h2><p>The admin (master) token can rotate a bot token with <code>POST /api/tokens/&lt;bot&gt;</code> (the new token is shown once; the old one stops working) or revoke it with <code>DELETE /api/tokens/&lt;bot&gt;</code>. Tokens are stored only as SHA-256 hashes.</p>
</body></html>'''
