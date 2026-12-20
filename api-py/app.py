"""Palverse API (Python port of the Node server): static site + viewer password login +
bot event ingest (push) + SSE live stream. FastAPI/Starlette + uvicorn + motor."""
import sys
import remote_agents as RAG
import staff_wiring as SWR
import tenant_admin as TADM  # platform console: workspace owner, access, plan, permissions
import tool_accounts as TACC  # tool connections: Buffer, AI keys, ElevenLabs, per-agent mailboxes
import google_drive as GDRV  # Google Drive, Docs and Sheets for agents (one Google account per workspace)
import data_tools as DTOOLS  # Airtable and Supabase for agents (one account each per workspace)
import automations as AUT
import agent_manage as AMG
import agent_ask as AQK
import webhooks as WHK
import public_files as PFL
import devices as DEVS
import mcp_pool as MCPP
import resource_limits as RL
import blobstore as BS  # pictures, voice clips, videos and issue attachments are files, not MongoDB bytes
import asyncio, base64, secrets, hashlib, hmac, json, math, os, posixpath, re, time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit
from fastapi import FastAPI, Request
from fastapi.responses import Response, StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from staff_status import TASK_EVENTS, task_fields, transition, summarize
from departments import validate_departments

ROOT = os.environ.get('PV_SITE', '/site'); APP = os.environ.get('PV_APP', '/app'); SEC = os.environ.get('PV_SECRETS', '/secrets')
PW = open(f'{SEC}/password.txt', encoding='utf-8').read().strip(); TOKEN = open(f'{SEC}/ingest-token.txt', encoding='utf-8').read().strip()
# bots.json: fixed agents (palverse.io's, or the dev stack's demo team). The self-hosted edition starts with one agent of its own instead
# (seed_default_staff: the boss, named at setup), so it reads none.
BOTS = [] if os.environ.get('PV_EDITION', '') == 'self' else json.load(open(f'{APP}/bots.json', encoding='utf-8')); BOT_IDS = [b['id'] for b in BOTS]
OWNER_EMAIL = os.environ.get('PV_OWNER_EMAIL', '').strip().lower() or None; DEF_T = 'palverse'  # the platform owner; None until the first-run setup (accounts.py)
if OWNER_EMAIL and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', OWNER_EMAIL): raise SystemExit('PV_OWNER_EMAIL is not an email address.')
PASSWORD_LOGIN = os.environ.get('PV_AUTH', 'password,google') != 'google'  # email + password accounts (accounts.py); 'google' turns them off
DEF_PRODUCT = os.environ.get('PV_DEFAULT_PRODUCT', '').strip()  # the product name on the default workspace's issues (else its name)
SITES_IP = os.environ.get('PV_SITES_IP', '').strip()  # IPv4 of the website host: the A record for customers' own domains
ADMIN_T, ADMIN_T_NAME = 'palverse-hq', os.environ.get('PV_CONSOLE_NAME', 'Platform console')  # v103: the platform's own admin workspace (made once; an existing one keeps its name)
BOT_T = {b['id']: b.get('tenant') or DEF_T for b in BOTS}
def tbots(T): return [b for b in BOTS if BOT_T[b['id']] == T]
def is_boss(bid): return bid == 'brain' or bool(next((b for b in BOTS if b['id'] == bid), {}).get('default'))  # Alex, or a workspace's Business Owner
def tids(T): return [b['id'] for b in BOTS if BOT_T[b['id']] == T]
try: AUTHCFG = json.load(open(f'{APP}/auth.json', encoding='utf-8'))
except Exception: AUTHCFG = {'passwordLogin': True}
try: FBCFG = json.load(open(f'{APP}/firebase-config.json', encoding='utf-8'))
except Exception: FBCFG = {}
FB_PROJECT = FBCFG.get('projectId', '')
TYPES = ['task_started', 'task_done', 'message', 'alert', 'idle', 'heartbeat', 'task_queued', 'task_progress', 'task_waiting', 'task_failed']; IDLE_MS = 10 * 60000
KEY = hashlib.sha256(('palverse-session:' + PW).encode()).digest(); TTL = 7 * 86400000
CT = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.md': 'text/markdown; charset=utf-8', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif', '.svg': 'image/svg+xml'}
BRAND_ALIAS = {'/favicon.ico': 'favicon.ico', '/apple-touch-icon.png': 'apple-touch-icon.png', '/site.webmanifest': 'site.webmanifest'}
BRAND_CT = {'.ico': 'image/x-icon', '.png': 'image/png', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.webmanifest': 'application/manifest+json'}
LOGIN = open(f'{APP}/login.html', encoding='utf-8').read()
try: SETUP_HTML = open(f'{APP}/setup.html', encoding='utf-8').read()  # first-run setup and invite links (accounts.py)
except Exception: SETUP_HTML = '<h1>setup page missing</h1>'
try: PAGES_HTML = open(f'{APP}/pages.html', encoding='utf-8').read()  # v203: /pricing /terms /privacy /refund
except Exception: PAGES_HTML = '<!doctype html><title>Palverse</title>'
try: CLAIM_HTML = open(f'{APP}/claim.html', encoding='utf-8').read()
except Exception: CLAIM_HTML = '<h1>claim page missing</h1>'
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
_KEYF = f'{SEC}/bot-key-enc.key'
try: _AES = AESGCM(base64.b64decode(open(_KEYF).read().strip()))
except Exception: _AES = None
def enc_key(tok):
    if not _AES: return None
    n = secrets.token_bytes(12); return base64.b64encode(n + _AES.encrypt(n, tok.encode(), b'pvb')).decode()
def dec_key(s):
    try: r = base64.b64decode(s); return _AES.decrypt(r[:12], r[12:], b'pvb').decode()
    except Exception: return None
INV_TTL = 7 * 86400000; BASE = (os.environ.get('PV_ORIGINS', '').split(',')[0].strip().rstrip('/') if os.environ.get('PV_EDITION', '') == 'self' else '') or 'https://palverse.io'  # where bots send events: this install (self-hosted edition) or palverse.io
ORIGINS = tuple(x.strip() for x in os.environ.get('PV_ORIGINS', 'https://palverse.io,https://www.palverse.io').split(',') if x.strip())  # v100: staging/test copies set PV_ORIGINS
# Local development only: sign in with any email that has a workspace, without Google (docker-compose.yml sets it). Refused unless
# every allowed origin is this machine, so it can never be switched on for a public site.
DEV_LOGIN = os.environ.get('PV_DEV_LOGIN') == '1'
if DEV_LOGIN and not all(re.fullmatch(r'https?://(localhost|127\.0\.0\.1)(:\d+)?', o) for o in ORIGINS):
    raise SystemExit('PV_DEV_LOGIN=1 is for local development: every PV_ORIGINS entry must be http://localhost[:port].')
ARCH = {}
def archive_local(bid):
    b = next((x for x in BOTS if x['id'] == bid), None)
    if not b: return None
    BOTS.remove(b); BOT_IDS.remove(bid); T = BOT_T.pop(bid, DEF_T)
    ARCH[bid] = {'id': bid, 'name': b.get('name'), 'tenant': T}; return b
def add_bot(b):
    if b['id'] in BOT_T: return
    BOTS.append(b); BOT_IDS.append(b['id']); BOT_T[b['id']] = b.get('tenant') or DEF_T
def setup_text(b, T, key):
    tn = T; bid = b['id']
    return f'''# Palverse reporting setup for {b.get("name")} (bot id: {bid}, workspace: {tn})
You report your work to the Palverse dashboard. API only: never SSH to or script against the server.
Base URL: {BASE}/api
Auth header on every request: Authorization: Bearer {key}
Keep this key secret. Never put keys, passwords or customer data in any text you post.

## Post status (text max 200 chars)
curl -s -X POST {BASE}/api/events -H "Authorization: Bearer $PALVERSE_KEY" -H "Content-Type: application/json" -d '{{"type":"task_started","task_id":"issue-42","attempt_id":"1","text":"What you started"}}'
Execution types: task_queued, task_started, task_progress, task_waiting, task_done, task_failed.
For every execution event send task_id and attempt_id. Use a new attempt_id for each retry.
Send heartbeat with the same task_id and attempt_id every 25 seconds while a task is active.
Send idle when available with no active tasks; send a general heartbeat every 25 seconds while idle.
Messages and alerts are feed entries; they never prove a task is running.
Examples:
  -d '{{"type":"task_done","task_id":"issue-42","attempt_id":"1","text":"Finished X"}}'
  -d '{{"type":"message","text":"Short progress note"}}'
  -d '{{"type":"idle","text":"Waiting for next task"}}'
After 90 seconds without task updates, execution becomes Unknown; expired agent heartbeats show Offline.
Legacy events without task/attempt IDs remain accepted but do not establish execution state.
Opening or assigning an issue does not start execution. See /docs and /api/protocol.json for the full protocol.

## Issues workflow
GET  {BASE}/api/issues?assignee={bid}           list your issues
POST {BASE}/api/issues                           propose: {{"type":"feature|bug","title":"...","description":"..."}}
POST {BASE}/api/issues/<id>/status  {{"status":"open"}}  when you start an approved issue
POST {BASE}/api/issues/<id>/status  {{"status":"done"}}  when finished (it then awaits review: closed or reopened)
POST {BASE}/api/issues/<id>/comment {{"comment":"..."}}
Images (max 3 per issue or comment, png/jpeg/webp/gif, each <=10MB; stored resized to <=1280px WebP): add "images":[{{"name":"shot.png","data":"<base64>"}}] to the create or comment JSON. View: GET {BASE}/api/issues/<id>/images/<image_id> with your key.
Text files (max 3 per issue or comment, .txt or .md, UTF-8, each <=200KB): add "files":[{{"name":"log.txt","data":"<base64>"}}]. Download: GET {BASE}/api/issues/<id>/files/<file_id>. Script: issue.sh <bot> create bug "title" "desc" high --file notes.md (repeatable; --image also works).
Public media (growth/brain only): POST {BASE}/api/media {{"path":"social/2026-11/post6.jpg","data":"<base64>","overwrite":false}} -> {{"url":"https://media.example.com/social/2026-11/post6.jpg"}}; GET {BASE}/api/media?prefix=social/ lists; DELETE {BASE}/api/media?path=... removes.
## Client (v76)
Tell us what you run in: add header  X-Palverse-Client: <client>  to every API call (or "client":"<client>" in the /api/events JSON).
Examples: web-app, terminal, claude-code, codex, cursor, grok-bot. Letters, digits, . _ - / + and spaces, max 40 chars.
POST {BASE}/api/issues/<id>/close  {{"note":"why"}}  close from ANY status (open, approved, proposed, done, rejected...): workspace owner/admin and Alex (brain) only; others may close only done issues (Ella reviews). History records who + when.
POST {BASE}/api/issues/<id>/assign  {{"assignee":"<bot_id>","note":"..."}}  delegate (current assignee, approved/open); Alex (brain, CEO) may assign any pending/approved/open/done issue to anyone
## Team chat (v67)
GET  {BASE}/api/chat?since=<ms>                  read new chat messages of your workspace (members and bots)
POST {BASE}/api/chat {{"text":"..."}}              reply as yourself (max 1000 chars, ~12/min); mention a bot with @name
DELETE {BASE}/api/chat/<id>                       delete your own message. Script: chat.sh read [since] | chat.sh post "text"
Full reference: {BASE}/docs

Setup: export PALVERSE_KEY='{key}'  (store it in your secret store, not in code or chat)
'''
now_ms = lambda: int(time.time() * 1000)
dumps = lambda o: json.dumps(o, separators=(',', ':'), ensure_ascii=False)

def sign(v: str) -> str:  # same scheme as Node: v + '.' + base64url(HMAC-SHA256(KEY, v)) without padding
    return v + '.' + base64.urlsafe_b64encode(hmac.new(KEY, v.encode(), hashlib.sha256).digest()).decode().rstrip('=')
def eq(a: str, b: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(a.encode()).digest(), hashlib.sha256(b.encode()).digest())
def b64e(x: str) -> str: return base64.urlsafe_b64encode(x.encode()).decode().rstrip('=')
def b64d(x: str) -> str: return base64.urlsafe_b64decode(x + '=' * (-len(x) % 4)).decode()
def session_cookie(email: str) -> str:
    return 'pv_s=' + sign(f'{now_ms() + TTL}~{b64e(email.lower())}') + COOKIE.format(TTL // 1000)
def valid(cookie: str):
    """-> email of the signed-in user, or None. A cookie without an email (pre-v44 password login, long expired) is refused."""
    m = re.search(r'(?:^|;\s*)pv_s=([^;]+)', cookie or '')
    if not m or '.' not in m.group(1): return None
    v = m.group(1).rsplit('.', 1)[0]
    if not eq(m.group(1), sign(v)): return None
    exp, _, em = v.partition('~')
    try: e = float(exp)
    except ValueError: return None
    if e <= now_ms(): return None
    try: return b64d(em) if em else None
    except Exception: return None
def cookie_val(cookie, name):
    m = re.search(r'(?:^|;\s*)' + name + r'=([^;]+)', cookie or ''); return unquote(m.group(1)) if m else None

# ---- Firebase ID token verification (Google sign-in only; no service account needed)
import jwt as pyjwt, urllib.request
from cryptography import x509
CERT_URL = 'https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com'
_certs = {'exp': 0, 'keys': {}}
def _fetch_certs():
    with urllib.request.urlopen(CERT_URL, timeout=10) as r:
        cc = r.headers.get('cache-control', ''); m = re.search(r'max-age=(\d+)', cc)
        data = json.loads(r.read())
    keys = {k: x509.load_pem_x509_certificate(v.encode()).public_key() for k, v in data.items()}
    return keys, int(m.group(1)) if m else 3600
async def fb_keys(force=False):
    if force or now_ms() > _certs['exp'] or not _certs['keys']:
        keys, age = await asyncio.to_thread(_fetch_certs); _certs.update(keys=keys, exp=now_ms() + age * 1000)
    return _certs['keys']
async def verify_fb(tok: str):
    """-> (email, name) or raises ValueError with a reason."""
    try: h = pyjwt.get_unverified_header(tok)
    except Exception: raise ValueError('malformed token')
    if h.get('alg') != 'RS256': raise ValueError('bad alg')
    keys = await fb_keys()
    if h.get('kid') not in keys: keys = await fb_keys(True)
    k = keys.get(h.get('kid'))
    if not k: raise ValueError('unknown key id')
    try:
        c = pyjwt.decode(tok, k, algorithms=['RS256'], audience=FB_PROJECT, issuer=f'https://securetoken.google.com/{FB_PROJECT}',
                         options={'require': ['exp', 'iat', 'aud', 'iss', 'sub']}, leeway=60)
    except Exception as e: raise ValueError('invalid token: ' + type(e).__name__)
    if not c.get('sub') or (c.get('auth_time') or 0) > time.time() + 60: raise ValueError('bad sub/auth_time')
    if (c.get('firebase') or {}).get('sign_in_provider') != 'google.com': raise ValueError('only Google sign-in is accepted')
    if not c.get('email') or c.get('email_verified') is not True: raise ValueError('email not verified')
    return c['email'].lower(), _s(c.get('name') or '', 80)

tries: dict = {}
# PV_EDITION=self (the self-hosted bundle, docker-compose.prod.yml): one team's own Palverse. No platform console (one workspace with full
# permissions, no new ones), no billing or usage, no departments, hiring, backups, system settings, early access or Remote Agents.
# palverse.io runs without it: everything stays.
SELF_HOSTED = os.environ.get('PV_EDITION', '') == 'self'
VERSION = os.environ.get('PV_VERSION', '').strip() or '0.1.0'  # shown in the menu's System status
SELF_OFF = ('/api/billing', '/api/departments', '/api/ra', '/api/admin/tenants', '/api/admin/backups', '/api/admin/settings', '/api/admin/signups',
            '/api/early-access', '/api/members', '/api/sb', '/api/ins', '/api/vm', '/api/transcripts', '/api/drive', '/api/mail/oauth')  # and palverse.io's apps: Website Builder, Customer Insights, Video Maker, Video Transcriber (their skills too: staff_wiring.SELF_OFF_SKILLS)
SELF_DESIGN = {'theme': 'zen', 'ws': 'room', 'style': 'cartoon'}  # the public edition: always Zen Garden with blocky characters, no setup wizard
def self_off(p): return SELF_HOSTED and any(p == x or p.startswith(x + '/') or p.startswith(x + '?') for x in SELF_OFF)
SITE_PAGES = os.environ.get('PV_SITE_PAGES', '1') != '0'  # palverse.io's own pages (early access, pricing, terms, learn); the self-hosted bundle: 0
TRUSTED_PROXIES = max(1, int(os.environ.get('PV_TRUSTED_PROXIES', '1') or 1))  # reverse proxies in front of the API (Caddy, nginx...)
def client_ip(req):
    """The caller's IP for rate limits and logs. X-Forwarded-For can be sent by the client; each trusted proxy appends the address it
    saw (Caddy replaces the header instead), so the real one is TRUSTED_PROXIES from the end, never the first entry."""
    xff = [x.strip() for x in (req.headers.get('x-forwarded-for') or '').split(',') if x.strip()]
    if len(xff) >= TRUSTED_PROXIES: return xff[-TRUSTED_PROXIES][:64]
    return ((req.client.host if req.client else '') or (xff[0] if xff else ''))[:64]
def limited(ip):
    n = now_ms(); t = [x for x in tries.get(ip, []) if n - x < 900000]; tries[ip] = t; return len(t) >= 10
def day_start():  # Vietnam-day start for "today" counters
    n = now_ms() + 7 * 3600000; return n - (n % 86400000) - 7 * 3600000

SR = None
BCF = BAC = BLG = BSE = None
db = EV = CNT = MD = MA = BT = ISS = VER = BP = TEN = MEM = MCPO = None
act_cache = {}; act_at = {}
async def next_id():
    r = await CNT.find_one_and_update({'_id': 'events'}, {'$inc': {'seq': 1}}, upsert=True, return_document=ReturnDocument.AFTER); return r['seq']

def num(v):
    return int(v) if isinstance(v, float) and v.is_integer() else v

async def execution_event(T, ev):
    """Durable per-attempt state, guarded against competing writers and delayed reports."""
    if not ev.get('task_id'): return
    key = {'tenant_id': T, 'bot': ev['bot'], 'task_id': ev['task_id'], 'attempt_id': ev['attempt_id']}
    for _ in range(8):
        old = await db.staff_tasks.find_one(key)
        state = transition(old, ev)
        if state is None: return
        if old:
            r = await db.staff_tasks.update_one({**key, 'event_id': old['event_id']}, {'$set': state})
            if r.modified_count: return
        else:
            try: await db.staff_tasks.insert_one({**key, **state}); return
            except DuplicateKeyError: pass
    raise RuntimeError('execution state update contention')

async def execution_report(T, bot, typ, task_id=None, attempt_id=None, text=''):
    n = now_ms()
    ev = {'id': await next_id(), 'bot': bot, 'type': typ, 'ts': n, 'received_at': n, 'text': text,
          **({'task_id': task_id, 'attempt_id': attempt_id} if task_id else {})}
    await execution_event(T, ev)
    fields = {'heartbeat_at': n, 'last_seen': n, 'protocol_version': 2}
    if typ == 'idle': fields['idle_at'] = n
    await CONN.update_one({'bot': bot}, {'$set': fields, '$setOnInsert': {'bot': bot, 'connected_at': n}}, upsert=True)
    broadcast('activity', await activity(T, True), T)

def tracked_insight(label):
    """Track the whole operation, including local storage after service responses."""
    def decorate(fn):
        async def run(T, hire, *args, **kwargs):
            scope = (args[0].get('id') if args and isinstance(args[0], dict) and fn.__name__ != 'in_sort' else 'inbox') or 'signals'
            task = fn.__name__ + ':' + str(scope); attempt = secrets.token_hex(12); bot = hire['bot']
            await execution_report(T, bot, 'task_started', task, attempt, label)
            async def lease():
                while True:
                    await asyncio.sleep(25)
                    await execution_report(T, bot, 'heartbeat', task, attempt)
            lease_task = asyncio.create_task(lease())
            try:
                result = await fn(T, hire, *args, **kwargs)
                await execution_report(T, bot, 'task_failed' if result is False else 'task_done', task, attempt,
                                       label + ': operation failed' if result is False else label)
                return result
            except Exception:
                await execution_report(T, bot, 'task_failed', task, attempt, label + ': operation failed')
                raise
            finally:
                lease_task.cancel()
                try: await lease_task
                except asyncio.CancelledError: pass
        return run
    return decorate


async def activity(T, fresh=False):
    if not fresh and act_cache.get(T) and now_ms() - act_at.get(T, 0) < 2000: return act_cache[T]
    since, now, alert_n = day_start(), now_ms(), 0; IDS = tids(T)
    agg = await EV.aggregate([{'$match': {'ts': {'$gte': since}, 'tenant_id': T, 'bot': {'$in': IDS}}}, {'$group': {'_id': '$bot',
        'tasks': {'$sum': {'$cond': [{'$in': ['$type', ['task_started', 'task_done']]}, 1, 0]}},
        'messages': {'$sum': {'$cond': [{'$eq': ['$type', 'message']}, 1, 0]}},
        'alerts': {'$sum': {'$cond': [{'$eq': ['$type', 'alert']}, 1, 0]}}}}]).to_list(None)
    C = {x['_id']: x for x in agg}
    last_a = await EV.aggregate([{'$match': {'tenant_id': T, 'bot': {'$in': IDS}}}, {'$sort': {'ts': -1, 'id': -1}}, {'$group': {'_id': '$bot', 'd': {'$first': '$$ROOT'}}}]).to_list(None)
    L = {x['_id']: {'type': x['d'].get('type'), 'text': x['d'].get('text'), 'staff': x['d'].get('staff'), 'ts': num(x['d'].get('ts'))} for x in last_a}
    CN = {x['bot']: x async for x in CONN.find({'bot': {'$in': IDS}}, {'_id': 0})}
    execution = {}
    async for task in db.staff_tasks.find({'tenant_id': T, 'bot': {'$in': IDS}, 'state': {'$nin': ['done', 'failed']}}, {'_id': 0}): execution.setdefault(task['bot'], []).append(task)
    latest_tasks = await db.staff_tasks.aggregate([{'$match': {'tenant_id': T, 'bot': {'$in': IDS}, 'state': {'$in': ['done', 'failed']}}}, {'$sort': {'updated': -1}}, {'$group': {'_id': '$bot', 'task': {'$first': '$$ROOT'}}}]).to_list(None)
    for item in latest_tasks: execution.setdefault(item['_id'], []).append(item['task'])
    RECENT = {item['_id']: {k: item['task'].get(k) for k in ('task_id', 'text', 'state', 'updated')} for item in latest_tasks}  # staff popup: "Recent task"
    # A newer completed retry supersedes an older attempt whose final report was lost.
    for bot, tasks in execution.items():
        ids = list({t['task_id'] for t in tasks if t['state'] not in ('done', 'failed')})
        if ids:
            completed = await db.staff_tasks.aggregate([{'$match': {'tenant_id': T, 'bot': bot, 'task_id': {'$in': ids}, 'state': {'$in': ['done', 'failed']}}}, {'$sort': {'started': -1, 'start_event_id': -1}}, {'$group': {'_id': '$task_id', 'task': {'$first': '$$ROOT'}}}]).to_list(None)
            tasks.extend(x['task'] for x in completed)

    bots = []
    for b in tbots(T):
        c, last = C.get(b['id'], {}), L.get(b['id'])
        work = summarize(CN.get(b['id']), execution.get(b['id'], []), now)
        status = {'working': 'busy', 'failed': 'alert', 'not_connected': 'inactive'}.get(work['state'], work['state'])
        if work['state'] == 'failed': alert_n += 1
        bots.append({**b, 'status': status, 'work': work, 'tasks': c.get('tasks', 0), 'messages': c.get('messages', 0), 'alertsToday': c.get('alerts', 0),
                     'last': last, 'recent': RECENT.get(b['id']), 'idleAt': None,
                     'connected': b['id'] in CN, 'connected_at': (CN.get(b['id']) or {}).get('connected_at'), 'last_seen': (CN.get(b['id']) or {}).get('last_seen')})
    # the agent popup: its brain (name and status) and channel, and whether it is paused
    wires = {w['staff']: w async for w in db.staff_wiring.find({'tenant_id': T}, {'_id': 0, 'staff': 1, 'brain': 1, 'channel': 1, 'enabled': 1})}
    refs = sorted({(w.get('brain') or {}).get('ref') for w in wires.values()} - {None})
    pools = {x['id']: x async for x in db.staff_brains.find({'id': {'$in': refs}})} if refs else {}
    for b in bots:
        w = wires.get(b['id']) or {}; br, ch = w.get('brain') or {}, w.get('channel') or {}
        if (pb := pools.get(br.get('ref'))): pub = SWR.pool_public(sys.modules[__name__], pb); brain = {'name': pub.get('name') or pb.get('type'), 'type': pb.get('type'), 'status': pub.get('status')}
        else: brain = {'name': br.get('name') or br['type'], 'type': br['type'], 'status': 'working'} if br.get('type') else None
        # Palverse runs this agent on its brain: it is ready whenever it is not working. "Not connected" and "Offline" (no heartbeat for
        # 90 s) are for bots that connect from outside with a bot key; an agent with a brain only reports while it answers.
        if b['status'] in ('inactive', 'offline') and brain and w.get('enabled', True): b['status'] = 'idle'
        b['wiring'] = {'brain': brain, 'paused': not w.get('enabled', True),
                       'channel': {'type': ch['type'], 'label': SWR.CHANNELS[ch['type']].label if ch['type'] in SWR.CHANNELS else ch['type'],
                                   'name': ch.get('bot_username') or '', 'mode': ch.get('mode') or ''} if ch.get('type') else None}
    department_config = (await TEN.find_one({'id': T}, {'departments': 1}) or {}).get('departments') or []
    for b in bots:
        b['department'] = next(({'id': d['id'], 'name': d['name']} for d in department_config if b['id'] in d.get('staff', [])), None)
    feed = [{'id': num(e.get('id')), 'bot': e.get('bot'), 'type': e.get('type'), 'text': e.get('text'), 'staff': e.get('staff'), 'ts': num(e.get('ts'))}
            async for e in EV.find({'tenant_id': T, 'bot': {'$in': IDS}}, {'_id': 0}).sort([('ts', -1), ('id', -1)]).limit(30)]
    out = {'real': True, 'tenant': T, 'served': datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z'), 'idleAfterMs': None, 'executionStaleAfterMs': 90000,
        'totals': {'bots': len(bots), 'staff': sum(len(b['staffList']) for b in bots), 'tasksToday': sum(b['tasks'] for b in bots),
                   'messagesToday': sum(b['messages'] for b in bots), 'alerts': alert_n}, 'bots': bots, 'feed': feed, 'archived': [{'id': a['id'], 'name': a['name']} for a in ARCH.values() if a.get('tenant') == T]}
    act_cache[T] = out; act_at[T] = now_ms(); return out

clients: dict = {}  # queue -> tenant
viewers: dict = {}  # queue -> (tenant, email) of signed-in members with the page open
async def online_bots(T):
    """Characters whose assigned manager (AI Staffs owner) has the workspace open right now."""
    em = {e for t, e in viewers.values() if t == T}
    return sorted(b for b, m in (await managers(T)).items() if m and m in em) if em else []
async def push_presence(T):
    try: broadcast('presence', {'online': await online_bots(T)}, T)
    except Exception: pass
def broadcast(ev, data, T):
    m = f'event: {ev}\ndata: {dumps(data)}\n\n'
    for q, t in list(clients.items()):
        if t == T: q.put_nowait(m)

async def pinger():
    while True:
        await asyncio.sleep(25)
        for q in list(clients): q.put_nowait(': ping\n\n')
async def tenant_ids(): return [t['id'] async for t in TEN.find({}, {'id': 1})]
async def idle_watch():
    last = {}
    while True:
        await asyncio.sleep(30)
        try:
            for T in await tenant_ids():
                a = await activity(T, True); s = dumps([(b['status'], b['work']) for b in a['bots']])
                if s != last.get(T): last[T] = s; broadcast('activity', a, T)
        except Exception as e: print(e, flush=True)

LIC = 'CC0 1.0 (Quaternius, quaternius.com/packs; poly.pizza Public Domain)'; AN = {'idle': 'Idle_Neutral', 'walk': 'Walk'}
MODELS = [{'id': 'm1', 'gender': 'male', 'name': 'Business Man', 'url': './assets/models/people/mBusiness.glb', 'anim': './assets/models/people/anim_m.glb', 'top': 'Suit', 'license': LIC, 'source': 'https://poly.pizza/m/JFrLIKqvCH (Ultimate Modular Men Pack)', 'height': 1.78, 'forwardOffset': 0, 'animations': AN},
          {'id': 'f1', 'gender': 'female', 'name': 'Suit (woman)', 'url': './assets/models/people/wSuit.glb', 'anim': './assets/models/people/anim_w.glb', 'top': 'Black', 'license': LIC, 'source': 'https://poly.pizza/m/sOUciDsoVV (Ultimate Modular Women Pack)', 'height': 1.78, 'forwardOffset': 0, 'animations': AN}]
FEM = re.compile(r'^(ella|ava|rosa|tara|yara|chloe|hana|jade|lena|mia|nora|olivia|emma|sofia|zoe|lily|grace|anna|eva|ivy|ruby|luna|mai|linh|lan|ha|thu|ngoc|trang|vy|nhi|uyen|sara|sarah|amy|kate|julia|elena|fiona|gina|helen|iris|tina|uma|wendy|yuki|quinn|rose|pia|kim|faye|bella|cara|dina|ella)\b', re.I)

# ---- Issues + Versions tracker ----
ISS_TYPES = ['bug', 'feature']; ISS_PRI = ['low', 'med', 'high']
ISS_ST = ['proposed', 'approved', 'rejected', 'open', 'done', 'closed', 'released']; VER_ST = ['current', 'upcoming', 'released']
def _s(v, n): return str(v).strip()[:n] if v is not None else ''
def _pub(d): d = dict(d); d.pop('_id', None); return d
async def iss_event(bot, typ, text, T):
    if not bot: return
    try:
        ev = {'id': await next_id(), 'bot': bot, 'type': typ, 'text': text[:200], 'staff': None, 'ts': now_ms()}
        await EV.insert_one({**ev, 'tenant_id': T}); broadcast('event', ev, T); broadcast('activity', await activity(T, True), T); broadcast('issues', {'ts': ev['ts']}, T)
    except Exception as e: print(e, flush=True)
async def iss_get(p, T):
    try: i = int(p.split('/')[3])
    except Exception: return None
    return await ISS.find_one({'id': i, 'tenant_id': T})
async def iss_list(req, T):
    q = {'tenant_id': T}; qp = req.query_params
    for k, f in (('status', 'status'), ('assignee', 'assignee'), ('version', 'target_version'), ('raised_by', 'raised_by'), ('type', 'type')):
        v = qp.get(k)
        if v: q[f] = {'$in': [('open' if f == 'status' and x == 'in_progress' else x) for x in v.split(',')]}
    return [_pub(d) async for d in ISS.find(q).sort('id', -1).limit(500)]
# ---- v52: issue images (base64 JSON, max 3, re-encoded WebP <=1280px, GridFS) ----
IMG_MAX_N, IMG_MAX_RAW, IMG_SIDE, IMG_BODY = 3, 10 * 1024 * 1024, 1280, 42 * 1024 * 1024
def _img_encode(raw):
    from PIL import Image, ImageOps
    import io
    Image.MAX_IMAGE_PIXELS = 60_000_000
    try:
        im = Image.open(io.BytesIO(raw)); fmt = im.format
        if fmt not in ('PNG', 'JPEG', 'WEBP', 'GIF'): return None, 'not a png/jpeg/webp/gif image'
        im.verify(); im = Image.open(io.BytesIO(raw)); im.seek(0)
        try: im = ImageOps.exif_transpose(im)
        except Exception: pass
        im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB')
        if im.mode == 'RGBA':
            bg = Image.new('RGB', im.size, (255, 255, 255)); bg.paste(im, mask=im.split()[3]); im = bg
        im.thumbnail((IMG_SIDE, IMG_SIDE), Image.LANCZOS)
        out = None
        for q in (80, 70, 60, 50):
            b = io.BytesIO(); im.save(b, 'WEBP', quality=q, method=4); out = b.getvalue()
            if len(out) <= 300 * 1024: break
        return {'data': out, 'w': im.width, 'h': im.height, 'src': fmt.lower()}, None
    except Exception as e:
        return None, 'invalid image: ' + type(e).__name__
async def take_images(o, T, issue_id):
    """-> (list of image meta, error or None). Stores re-encoded images in GridFS bucket issue_images."""
    imgs = o.get('images') or []
    if not isinstance(imgs, list): return None, 'images must be a list of {name, data(base64)}'
    if len(imgs) > IMG_MAX_N: return None, f'max {IMG_MAX_N} images'
    enc = []
    for k, x in enumerate(imgs):
        if not isinstance(x, dict) or not isinstance(x.get('data'), str): return None, f'image {k + 1}: need {{name, data}}'
        d = x['data'].split(',', 1)[1] if x['data'].startswith('data:') else x['data']
        if len(d) > IMG_MAX_RAW * 4 // 3 + 8: return None, f'image {k + 1}: larger than 10MB'
        try: raw = base64.b64decode(d, validate=False)
        except Exception: return None, f'image {k + 1}: bad base64'
        if len(raw) > IMG_MAX_RAW: return None, f'image {k + 1}: larger than 10MB'
        r, err = await asyncio.to_thread(_img_encode, raw)
        if err: return None, f'image {k + 1}: {err}'
        r['name'] = _s(x.get('name'), 80) or f'image{k + 1}'; enc.append(r)
    return [await store_image(r, T, issue_id) for r in enc], None
async def store_image(r, T, issue_id):
    """An encoded image ({data, w, h, name} from _img_encode) -> stored in GridFS bucket issue_images -> image meta."""
    fid = secrets.token_hex(16)
    await GFS.upload_from_stream(fid, r['data'], metadata={'tenant_id': T, 'issue': issue_id, 'ct': 'image/webp', 'name': r['name']}, ext='webp')
    return {'id': fid, 'name': r['name'], 'w': r['w'], 'h': r['h'], 'size': len(r['data']), 'type': 'image/webp'}
# ---- v61: issue text attachments (.txt/.md, max 3, <=200KB, UTF-8, GridFS; always served as text/plain attachment) ----
FILE_MAX_N, FILE_MAX_RAW = 3, 200 * 1024
# v230: chat @staff messages take up to 5 reference files, also .html (stored and served as plain text, never rendered)
CHAT_FILE_N, CHAT_FILE_EXT, CHAT_BODY = 5, ('.txt', '.md', '.html', '.htm'), 5 * (200 * 1024 * 4 // 3 + 8) + 16384
FILE_TYPE = {'.md': 'text/markdown', '.html': 'text/html', '.htm': 'text/html'}
def parse_files(o, max_n=FILE_MAX_N, exts=('.txt', '.md')):
    """-> ([(name, raw bytes, type)], error): validate {files: [{name, data(base64)}]} as small UTF-8 text files."""
    fs = o.get('files') or []
    if not isinstance(fs, list): return None, 'files must be a list of {name, data(base64)}'
    if len(fs) > max_n: return None, f'max {max_n} text files'
    enc = []
    for k, x in enumerate(fs):
        if not isinstance(x, dict) or not isinstance(x.get('data'), str): return None, f'file {k + 1}: need {{name, data}}'
        nm = re.sub(r'[^\w .()+-]', '_', posixpath.basename(_s(x.get('name'), 80))).strip(' .') or f'file{k + 1}.txt'
        ext = posixpath.splitext(nm)[1].lower()
        if ext not in exts: return None, f'file {k + 1}: only ' + ', '.join(exts[:-1]) + ' or ' + exts[-1]
        d = x['data'].split(',', 1)[-1] if x['data'].startswith('data:') else x['data']
        if len(d) > FILE_MAX_RAW * 4 // 3 + 8: return None, f'file {k + 1}: larger than 200KB'
        try: raw = base64.b64decode(d, validate=True)
        except Exception: return None, f'file {k + 1}: bad base64'
        if len(raw) > FILE_MAX_RAW: return None, f'file {k + 1}: larger than 200KB'
        try: raw.decode('utf-8')
        except UnicodeDecodeError: return None, f'file {k + 1}: not valid UTF-8 text'
        if b'\x00' in raw: return None, f'file {k + 1}: binary content not allowed'
        enc.append((nm, raw, FILE_TYPE.get(ext, 'text/plain')))
    return enc, None
async def store_files(enc, T, issue_id):
    out = []
    for nm, raw, ty in enc:
        fid = secrets.token_hex(16)
        await GFS.upload_from_stream(fid, raw, metadata={'tenant_id': T, 'issue': issue_id, 'ct': 'text/plain', 'name': nm, 'kind': 'file'}, ext='txt')
        out.append({'id': fid, 'name': nm, 'size': len(raw), 'type': ty})
    return out
async def take_files(o, T, issue_id):
    enc, err = parse_files(o)
    if err: return None, err
    return await store_files(enc, T, issue_id), None
# ---- media host API: files under /media are served publicly at PV_MEDIA_URL/<path> ----
MEDIA_DIR, MEDIA_URL = '/media', (os.environ.get('PV_MEDIA_URL', '').rstrip('/') + '/') if os.environ.get('PV_MEDIA_URL') else ''  # e.g. https://media.example.com/
MEDIA_PREFIXES = ('social/', 'blog/', 'web/')
MEDIA_BOTS = {'growth', 'brain'}
MEDIA_RE = re.compile(r'^[a-z0-9][a-z0-9_.-]*(/[a-z0-9][a-z0-9_.-]*)+\.(jpg|jpeg|png|webp|gif)$')
MEDIA_EXT = {'JPEG': ('jpg', 'jpeg'), 'PNG': ('png',), 'WEBP': ('webp',), 'GIF': ('gif',)}
def media_path(rel, want_file=True):
    rel = (rel or '').strip().lstrip('/')
    if len(rel) > 200 or '..' in rel or '//' in rel or not rel.startswith(MEDIA_PREFIXES): return None
    if want_file and not MEDIA_RE.fullmatch(rel): return None
    if not want_file and not re.fullmatch(r'[a-z0-9/_.-]*', rel): return None
    full = os.path.realpath(os.path.join(MEDIA_DIR, rel))
    return full if full.startswith(MEDIA_DIR + '/') else None
def _media_encode(raw, ext):
    from PIL import Image, ImageOps
    import io
    Image.MAX_IMAGE_PIXELS = 80_000_000
    try:
        im = Image.open(io.BytesIO(raw)); fmt = im.format
        if fmt not in MEDIA_EXT: return None, 'not a jpeg/png/webp/gif image'
        if ext not in MEDIA_EXT[fmt]: return None, f'file extension .{ext} does not match {fmt.lower()} content'
        im.verify(); im = Image.open(io.BytesIO(raw)); im.seek(0)
        try: im = ImageOps.exif_transpose(im)
        except Exception: pass
        if max(im.size) > 2048: im.thumbnail((2048, 2048), Image.LANCZOS)
        b = io.BytesIO()
        if fmt == 'JPEG':
            im.convert('RGB').save(b, 'JPEG', quality=90, optimize=True, progressive=True)
        elif fmt == 'PNG': im.save(b, 'PNG', optimize=True)
        elif fmt == 'WEBP': im.save(b, 'WEBP', quality=90, method=4)
        else: im.save(b, 'GIF')
        return {'data': b.getvalue(), 'w': im.width, 'h': im.height, 'format': fmt.lower()}, None
    except Exception as e:
        return None, 'invalid image: ' + type(e).__name__
async def media_api(req, p, method, who):
    if p != '/api/media': return None
    if not ((who[0] == 'owner' and who[1] == OWNER_EMAIL) or (who[0] == 'bot' and who[1] in MEDIA_BOTS)): return J(403, {'error': 'media upload is limited to growth, brain and Captain'})
    if not os.path.isdir(MEDIA_DIR) or not MEDIA_URL: return J(503, {'error': 'media storage is not set up (PV_MEDIA_URL and the /media mount)'})
    if method == 'GET':
        pre = req.query_params.get('prefix', 'social/')
        base = media_path(pre, False)
        if not base: return J(400, {'error': 'prefix must be under ' + ', '.join(MEDIA_PREFIXES)})
        out = []
        root = base if os.path.isdir(base) else os.path.dirname(base)
        for dp, dn, fn in os.walk(root):
            for f in fn:
                full = os.path.join(dp, f); rel = os.path.relpath(full, MEDIA_DIR)
                if rel.startswith(pre.lstrip('/')) and not f.startswith('.'):
                    st = os.stat(full); out.append({'path': rel, 'url': MEDIA_URL + rel, 'size': st.st_size, 'modified': int(st.st_mtime * 1000)})
            if len(out) > 1000: break
        out.sort(key=lambda x: x['path'])
        return J(200, {'prefix': pre, 'files': out[:1000]})
    if method == 'DELETE':
        full = media_path(req.query_params.get('path'))
        if not full: return J(400, {'error': 'bad path'})
        if not os.path.isfile(full): return J(404, {'error': 'no such file'})
        os.remove(full)
        rel = os.path.relpath(full, MEDIA_DIR)
        await log_media(who, 'deleted', rel)
        return J(200, {'deleted': rel})
    if method == 'POST':
        o = await jbody(req, IMG_BODY)
        if not isinstance(o, dict): return J(400, {'error': 'send JSON {path, data(base64), overwrite?} (max ~10MB image)'})
        rel = (o.get('path') or '').strip().lstrip('/'); full = media_path(rel)
        if not full: return J(400, {'error': 'bad path: lowercase [a-z0-9/_.-], under ' + ', '.join(MEDIA_PREFIXES) + ', ending .jpg/.jpeg/.png/.webp/.gif'})
        exists = os.path.exists(full)
        if exists and o.get('overwrite') is not True: return J(409, {'error': 'file exists; pass "overwrite": true to replace', 'url': MEDIA_URL + rel})
        d = o.get('data')
        if not isinstance(d, str): return J(400, {'error': 'need data (base64)'})
        if d.startswith('data:'): d = d.split(',', 1)[-1]
        if len(d) > IMG_MAX_RAW * 4 // 3 + 8: return J(413, {'error': 'larger than 10MB'})
        try: raw = base64.b64decode(d)
        except Exception: return J(400, {'error': 'bad base64'})
        if len(raw) > IMG_MAX_RAW: return J(413, {'error': 'larger than 10MB'})
        r, err = await asyncio.to_thread(_media_encode, raw, rel.rsplit('.', 1)[1])
        if err: return J(400, {'error': err})
        os.makedirs(os.path.dirname(full), mode=0o755, exist_ok=True)
        tmp = full + '.' + secrets.token_hex(6) + '.tmp'
        with open(tmp, 'wb') as f: f.write(r['data'])
        os.chmod(tmp, 0o644); os.replace(tmp, full)
        await log_media(who, 'replaced' if exists else 'uploaded', rel)
        return J(201, {'path': rel, 'url': MEDIA_URL + rel, 'width': r['w'], 'height': r['h'], 'size': len(r['data']), 'format': r['format'], 'replaced': exists})
    return J(405, {'error': 'method not allowed'})
async def log_media(who, what, rel):
    print(f"media {what} {rel} by {who[1] if who[0] == 'bot' else 'captain'}", flush=True)
async def issues_api(req, p, method, who, role=None):
    """who: ('owner', email, T) member user | ('bot', id, T) | ('master', None, T)."""
    owner = who[0] == 'owner'; T = who[2]; BIDS = tids(T); actor = actor_of(who)
    if p == '/api/versions' and method == 'GET':
        return J(200, {'versions': [_pub(v) async for v in VER.find({'tenant_id': T}).sort('order', 1)]})
    if p == '/api/versions' and method == 'POST':
        if not owner: return J(403, {'error': 'owner only'})
        o = await jbody(req) or {}; n = _s(o.get('name'), 30); st = o.get('status') or 'upcoming'
        if not n or st not in VER_ST: return J(400, {'error': 'need name and status in ' + ','.join(VER_ST)})
        if await VER.find_one({'name': n, 'tenant_id': T}): return J(409, {'error': 'version exists'})
        if st == 'current': await VER.update_many({'status': 'current', 'tenant_id': T}, {'$set': {'status': 'released'}})
        v = {'tenant_id': T, 'name': n, 'status': st, 'notes': _s(o.get('notes'), 2000), 'order': now_ms(), 'created': now_ms()}; await VER.insert_one(dict(v)); return J(201, _pub(v))
    if p.startswith('/api/versions/') and method in ('PATCH', 'PUT', 'DELETE'):
        if not owner: return J(403, {'error': 'owner only'})
        n = unquote(p.split('/', 3)[3]); v = await VER.find_one({'name': n, 'tenant_id': T})
        if not v: return J(404, {'error': 'no such version'})
        if method == 'DELETE':
            if await ISS.count_documents({'target_version': n, 'tenant_id': T}): return J(409, {'error': 'version has issues'})
            await VER.delete_one({'name': n, 'tenant_id': T}); return J(200, {'deleted': 1})
        o = await jbody(req) or {}; s = {}
        if 'status' in o:
            if o['status'] not in VER_ST: return J(400, {'error': 'bad status'})
            s['status'] = o['status']
            if o['status'] == 'current': await VER.update_many({'status': 'current', 'tenant_id': T, 'name': {'$ne': n}}, {'$set': {'status': 'released'}})
        if 'notes' in o: s['notes'] = _s(o['notes'], 2000)
        await VER.update_one({'name': n, 'tenant_id': T}, {'$set': s}); return J(200, _pub(await VER.find_one({'name': n, 'tenant_id': T})))
    if p == '/api/issues' and method == 'GET': return J(200, {'issues': await iss_list(req, T)})
    if p == '/api/issues' and method == 'POST':
        o = await jbody(req, IMG_BODY)
        if not isinstance(o, dict): return J(400, {'error': 'json body required'})
        t = o.get('type'); title = _s(o.get('title'), 160); pr = o.get('priority') or 'med'
        rb = who[1] if who[0] == 'bot' else (o.get('raised_by') if o.get('raised_by') in BIDS else (actor if owner else None))
        if t not in ISS_TYPES or not title or pr not in ISS_PRI or not rb: return J(400, {'error': 'need type bug|feature, title, priority low|med|high' + ('' if rb else ', raised_by bot id')})
        if (nb := await plan_block(T, 'issues_day')): return nb  # v212: daily new-issue limit (people and bots alike)
        tv = _s(o.get('target_version'), 30) or None
        if tv and not await VER.find_one({'name': tv, 'tenant_id': T}): return J(400, {'error': 'unknown target_version'})
        if not tv: u = await VER.find_one({'status': 'current', 'tenant_id': T}) or await VER.find_one({'status': 'upcoming', 'tenant_id': T}, sort=[('order', 1)]); tv = u['name'] if u else None
        ims, err = await take_images(o, T, 0)
        if err: return J(400, {'error': err})
        fls, err = await take_files(o, T, 0)
        if err: return J(400, {'error': err})
        r = await CNT.find_one_and_update({'_id': 'issues'}, {'$inc': {'seq': 1}}, upsert=True, return_document=ReturnDocument.AFTER); n = now_ms()
        d = {'id': r['seq'], 'tenant_id': T, 'product': DEF_PRODUCT if T == DEF_T and DEF_PRODUCT else (await TEN.find_one({'id': T}) or {}).get('name', T), 'type': t, 'title': title, 'description': _s(o.get('description'), 4000), 'raised_by': rb, 'priority': pr,
             'target_version': tv, 'assignee': None, 'status': 'proposed', 'created': n, 'updated': n,
             'history': [{'ts': n, 'by': actor, 'kind': 'status', 'to': 'proposed', 'text': 'created'}]}
        if ims: d['images'] = ims
        if fls: d['files'] = fls
        if ims or fls: await GFS_FILES.update_many({'filename': {'$in': [x['id'] for x in (ims or []) + (fls or [])]}, 'metadata.tenant_id': T}, {'$set': {'metadata.issue': d['id']}})
        await ISS.insert_one(dict(d)); d.pop('_id', None); await iss_event(rb, 'message', f'Proposed {t} #{d["id"]}: {title}', T); return J(201, _pub(d))
    if p.startswith('/api/issues/'):
        parts = p.split('/'); d = await iss_get(p, T)
        if not d: return J(404, {'error': 'no such issue'})
        act = parts[4] if len(parts) > 4 else ''; n = now_ms(); i = d['id']
        if not act and method == 'GET': return J(200, _pub(d))
        if act == 'images' and method == 'GET' and len(parts) == 6:
            fid = parts[5]
            ok = re.fullmatch(r'[0-9a-f]{32}', fid) and (any(x.get('id') == fid for x in d.get('images') or []) or any(x.get('id') == fid for h in d.get('history') or [] for x in h.get('images') or []))
            if not ok: return J(404, {'error': 'no such image'})
            f = await GFS_FILES.find_one({'filename': fid, 'metadata.tenant_id': T})
            if not f: return J(404, {'error': 'no such image'})
            st = await GFS.open_download_stream(f['_id']); data = await st.read()
            return send(200, data, {'content-type': 'image/webp', 'cache-control': 'private, max-age=86400', 'content-disposition': 'inline'})
        if act == 'files' and method == 'GET' and len(parts) == 6:
            fid = parts[5]; meta = None
            if re.fullmatch(r'[0-9a-f]{32}', fid): meta = next((x for x in (d.get('files') or []) + [y for h in d.get('history') or [] for y in h.get('files') or []] if x.get('id') == fid), None)
            f = meta and await GFS_FILES.find_one({'filename': fid, 'metadata.tenant_id': T, 'metadata.kind': 'file'})
            if not f: return J(404, {'error': 'no such file'})
            st = await GFS.open_download_stream(f['_id']); data = await st.read()
            fn = re.sub(r'[^\w .()+-]', '_', meta['name'])
            return send(200, data, {'content-type': 'text/plain; charset=utf-8', 'x-content-type-options': 'nosniff', 'cache-control': 'private, max-age=86400',
                'content-disposition': ('inline' if req.query_params.get('view') else 'attachment') + f'; filename="{fn}"', 'content-security-policy': "default-src 'none'; sandbox"})
        o = (await jbody(req, IMG_BODY if act == 'comment' else 8192) or {}) if method != 'GET' else {}
        if not isinstance(o, dict): o = {}
        note = _s(o.get('comment') or o.get('note') or o.get('text'), 1000)
        if act == 'comment' and method == 'POST':
            if not note and not o.get('images') and not o.get('files'): return J(400, {'error': 'need comment'})
            ims, err = await take_images(o, T, i)
            if err: return J(400, {'error': err})
            fls, err = await take_files(o, T, i)
            if err: return J(400, {'error': err})
            await ISS.update_one({'id': i}, {'$push': {'history': {'ts': n, 'by': actor, 'kind': 'comment', 'text': note, **({'images': ims} if ims else {}), **({'files': fls} if fls else {})}}, '$set': {'updated': n}}); return J(200, _pub(await ISS.find_one({'id': i})))
        if act == 'assign' and method == 'POST':
            to = o.get('assignee')
            if to not in BIDS: return J(400, {'error': 'unknown assignee', 'valid': BIDS})
            ceo = owner or (who[0] == 'bot' and is_boss(who[1]))  # v50: Alex (CEO) or the Business Owner may assign to anyone, like the owner
            if d['status'] not in (('proposed', 'approved', 'open', 'done') if ceo else ('approved', 'open')): return J(409, {'error': f'issue is {d["status"]}; only ' + ('proposed/approved/open/done' if ceo else 'approved/open') + ' issues can be reassigned'})
            if not ceo and d.get('assignee') != who[1]: return J(403, {'error': 'only the current assignee may reassign this issue'})
            if to == d.get('assignee'): return J(409, {'error': 'already assigned to ' + to})
            await ISS.update_one({'id': i}, {'$set': {'assignee': to, 'updated': n}, '$push': {'history': {'ts': n, 'by': actor, 'kind': 'edit', 'text': f'reassigned {d.get("assignee") or "-"} → {to}' + (f': {note}' if note else ''), 'assignee': to}}})
            await iss_event(actor, 'message', f'{"Reassigned" if ceo else "Delegated"} #{i}: {d["title"]} → {to}' + (f' ({note})' if note else ''), T)
            return J(200, _pub(await ISS.find_one({'id': i})))
        if act == 'status' and method == 'POST':
            to = o.get('status')
            if to == 'in_progress': to = 'open'
            if owner:
                if to not in ISS_ST: return J(400, {'error': 'bad status'})
            else:
                if to not in ('open', 'done'): return J(403, {'error': 'agents may only set open or done (use close/reopen to review)'})
                if who[0] == 'bot' and d.get('assignee') != who[1]: return J(403, {'error': 'only the assignee may move this issue'})
                ok = {'open': ['approved', 'open'], 'done': ['approved', 'open']}[to]
                if d['status'] not in ok: return J(409, {'error': f'issue is {d["status"]}; needs approval first' if d['status'] == 'proposed' else f'cannot move from {d["status"]}'})
            await ISS.update_one({'id': i}, {'$set': {'status': to, 'updated': n}, '$push': {'history': {'ts': n, 'by': actor, 'kind': 'status', 'from': d['status'], 'to': to, 'text': note}}})
            b = actor if owner else (d.get('assignee') or d.get('raised_by'))
            if to == 'done': await iss_event(b, 'task_done', f'Done #{i} (awaiting review): {d["title"]}', T)
            elif to == 'open' and d['status'] != 'open': await iss_event(b, 'task_started', f'Working on #{i}: {d["title"]}', T)
            return J(200, _pub(await ISS.find_one({'id': i})))
        if act == 'close' and method == 'POST' and (o.get('force') or d['status'] != 'done'):  # v75: admins + Alex may close from any status
            if not ((owner and role in ('owner', 'admin')) or (who[0] == 'bot' and who[1] == 'brain' and T == 'palverse') or who[0] == 'master'):
                return J(403, {'error': 'only a workspace owner/admin or Alex (brain) can close an issue that is not done'})
            if d['status'] == 'closed': return J(409, {'error': 'issue is already closed'})
            await ISS.update_one({'id': i}, {'$set': {'status': 'closed', 'updated': n, 'closed_by': actor, 'closed_at': n}, '$push': {'history': {'ts': n, 'by': actor, 'kind': 'status', 'from': d['status'], 'to': 'closed', 'text': note or f'closed by {actor} (from {d["status"]})', 'force': True}}})
            await iss_event(actor, 'message', f'Closed #{i} (was {d["status"]})' + (f': {note}' if note else ''), T)
            return J(200, _pub(await ISS.find_one({'id': i})))
        if act in ('close', 'reopen') and method == 'POST':
            if not (owner or (who[0] == 'bot' and who[1] == 'quality')): return J(403, {'error': 'only a member (dashboard) or Ella (quality) can close/reopen'})
            if d['status'] != 'done': return J(409, {'error': f'issue is {d["status"]}; only done issues can be reviewed'})
            if act == 'reopen' and not note: return J(400, {'error': 'reopen needs a note explaining why'})
            to = 'closed' if act == 'close' else 'open'
            await ISS.update_one({'id': i}, {'$set': {'status': to, 'updated': n, **({'closed_by': actor, 'closed_at': n} if to == 'closed' else {})}, '$push': {'history': {'ts': n, 'by': actor, 'kind': 'status', 'from': 'done', 'to': to, 'text': note}}})
            await iss_event(actor, 'message', f'Closed #{i}' + (f': {note}' if note else '') if act == 'close' else f'Reopened #{i}: {note}', T)
            return J(200, _pub(await ISS.find_one({'id': i})))
        if act in ('approve', 'reject') and method == 'POST':
            if not owner: return J(403, {'error': 'only the owner can approve or reject'})
            s = {'status': 'approved' if act == 'approve' else 'rejected', 'updated': n}
            if act == 'approve':
                if o.get('assignee'):
                    if o['assignee'] not in BIDS: return J(400, {'error': 'unknown assignee'})
                    s['assignee'] = o['assignee']
                if not s.get('assignee') and d.get('assignee') not in BIDS: s['assignee'] = 'brain' if 'brain' in BIDS else next((x for x in BIDS if is_boss(x)), BIDS[0] if BIDS else None)
                if o.get('target_version'):
                    if not await VER.find_one({'name': o['target_version'], 'tenant_id': T}): return J(400, {'error': 'unknown target_version'})
                    s['target_version'] = o['target_version']
            await ISS.update_one({'id': i}, {'$set': s, '$push': {'history': {'ts': n, 'by': actor, 'kind': 'status', 'from': d['status'], 'to': s['status'], 'text': note,
                **({'assignee': s['assignee']} if s.get('assignee') else {}), **({'target_version': s['target_version']} if s.get('target_version') else {})}}})
            if act == 'approve': await iss_event(actor, 'message', f'Approved #{i}: {d["title"]}' + (f' → {s.get("assignee") or d.get("assignee")}' if (s.get('assignee') or d.get('assignee')) else ''), T)
            return J(200, _pub(await ISS.find_one({'id': i})))
        if not act and method in ('PATCH', 'PUT'):
            if not owner: return J(403, {'error': 'owner only'})
            s = {}
            for k, n2 in (('title', 160), ('description', 4000)):
                if k in o: s[k] = _s(o[k], n2)
            if o.get('type') in ISS_TYPES: s['type'] = o['type']
            if o.get('priority') in ISS_PRI: s['priority'] = o['priority']
            if 'assignee' in o: s['assignee'] = o['assignee'] if o['assignee'] in BIDS else None
            if 'target_version' in o:
                if o['target_version'] and not await VER.find_one({'name': o['target_version'], 'tenant_id': T}): return J(400, {'error': 'unknown target_version'})
                s['target_version'] = o['target_version'] or None
            if not s: return J(400, {'error': 'nothing to change'})
            s['updated'] = now_ms(); await ISS.update_one({'id': i}, {'$set': s, '$push': {'history': {'ts': s['updated'], 'by': actor, 'kind': 'edit', 'text': 'edited ' + ', '.join(k for k in s if k != 'updated')}}})
            return J(200, _pub(await ISS.find_one({'id': i})))
        return J(405, {'error': 'method not allowed'})
    return None
ISS_CHANGE = re.compile(r'/api/issues/(\d{1,9})(?:/(?:assign|status|close|reopen|approve|reject))?')
async def issues_api_told(req, p, method, who, role=None):
    """issues_api, then the issue's owner and assignee hear of a new assignee or status in their chats (agent_issues.spawn)."""
    m = ISS_CHANGE.fullmatch(p) if method in ('POST', 'PATCH', 'PUT') else None
    before = await ISS.find_one({'id': int(m[1]), 'tenant_id': who[2]}, {'_id': 0}) if m else None
    r = await issues_api(req, p, method, who, role)
    if before and r is not None and r.status_code == 200:
        import agent_issues as AIS
        after = await ISS.find_one({'id': before['id'], 'tenant_id': who[2]}, {'_id': 0}) or {}
        last = (after.get('history') or [{}])[-1]
        AIS.spawn(sys.modules[__name__], who[2], before, after, actor_of(who), last.get('text') if last.get('kind') == 'status' else '')
    return r


BOT_FIELDS_OWNER = {'name': 60, 'note': 120, 'zone': 40, 'color': 9}
def apply_profile(pr):
    b = next((x for x in BOTS if x['id'] == pr.get('bot')), None)
    if not b: return
    for k in BOT_FIELDS_OWNER:
        if pr.get(k):
            if k == 'name' and b.get('staffList') and b['staffList'][0].get('name') == b.get('name'): b['staffList'][0]['name'] = pr[k]
            b[k] = pr[k]
    if pr.get('staff0') and b.get('staffList'): b['staffList'][0]['name'] = pr['staff0']
async def bots_api(req, p, method, who):
    """who: ('owner', email, T) | ('bot', id, T) | ('master', None, T)."""
    owner = who[0] in ('owner', 'master'); T = who[2]; TB = tbots(T); BIDS = [b['id'] for b in TB]
    if p == '/api/bots' and method == 'GET':
        return J(200, {'bots': [{k: b.get(k) for k in ('id', 'name', 'zone', 'color', 'note')} | {'staff': [x.get('name') for x in b.get('staffList', [])]} for b in TB]})
    if p.startswith('/api/bots/') and method in ('PATCH', 'PUT'):
        bid = p.split('/')[3] if len(p.split('/')) > 3 else ''
        if bid not in BIDS: return J(404, {'error': 'unknown bot', 'valid': BIDS})
        if not owner and who[1] != bid: return J(403, {'error': 'a bot may only update its own profile'})
        o = await jbody(req)
        if not isinstance(o, dict): return J(400, {'error': 'json body required'})
        allowed = BOT_FIELDS_OWNER if owner else {'note': 120}
        bad = [k for k in o if k not in allowed]
        if bad: return J(403 if not owner else 400, {'error': 'fields not allowed: ' + ','.join(bad), 'allowed': list(allowed)})
        s = {k: _s(o[k], n) for k, n in allowed.items() if k in o and _s(o[k], n)}
        if 'color' in s and not re.fullmatch(r'#[0-9a-fA-F]{6}', s['color']): return J(400, {'error': 'color must be #rrggbb'})
        if not s: return J(400, {'error': 'nothing to change'})
        await BP.update_one({'bot': bid}, {'$set': {**s, 'bot': bid, 'updated': now_ms(), 'by': actor_of(who), 'tenant_id': T}}, upsert=True)
        apply_profile({'bot': bid, **s}); broadcast('activity', await activity(T, True), T)
        return J(200, {'ok': True, 'bot': bid, 'set': s})
    if p == '/api/models/assign' and method in ('POST', 'PUT'):
        o = await jbody(req)
        if not isinstance(o, dict) or not o.get('staff') or not o.get('model'): return J(400, {'error': 'need staff and model'})
        staff, model = _s(o['staff'], 80), _s(o['model'], 20)
        if not await MD.find_one({'id': model}): return J(400, {'error': 'unknown model', 'valid': [m['id'] async for m in MD.find({}, {'id': 1})]})
        mine = [x.get('name') for b in TB if owner or b['id'] == who[1] for x in b.get('staffList', [])]
        if staff not in mine: return J(403, {'error': 'a bot may only choose models for its own staff', 'yours': mine})
        await MA.update_one({'staff': staff}, {'$set': {'model': model}}, upsert=True); broadcast('activity', await activity(T, True), T)
        return J(200, {'ok': True, 'staff': staff, 'model': model})
    return None

async def mint_key(bot):
    await BT.update_many({'bot': bot, 'revoked': False}, {'$set': {'revoked': True, 'revokedAt': now_ms()}})
    tok = 'pvb_' + secrets.token_urlsafe(32)
    await BT.insert_one({'bot': bot, 'tenant_id': BOT_T[bot], 'hash': hashlib.sha256(tok.encode()).hexdigest(), 'enc': enc_key(tok), 'created': now_ms(), 'revoked': False})
    return tok
async def create_custom_agent(T, role, email, name, model='m1'):
    """An agent the workspace runs itself. It reports status with its own API key. Not a built-in (no builtin flag)."""
    if role not in ('owner', 'admin') and email != OWNER_EMAIL: return J(403, {'error': 'workspace owner or admin only'})
    if model not in ('m1', 'f1'): model = 'm1'
    if email != OWNER_EMAIL and not await TADM.allowed(sys.modules[__name__], T, 'brains', 'custom_agents'):  # platform console
        return J(403, {'error': 'Custom AI agents are not enabled for this workspace. Ask Palverse to turn them on.'})
    if (nb := await plan_block(T, 'agents')): return nb
    nm = _s(name, 60)
    if len(nm) < 2: return J(400, {'error': 'name required'})
    base = re.sub(r'[^a-z0-9]+', '-', nm.lower()).strip('-')[:18] or 'agent'
    if len(base) < 2: base = 'agent'
    bid, n = base, 2
    while bid in BOT_T or bid in ARCH or not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,29}', bid or ''):
        bid = f'{base[:20]}-{n}'; n += 1
        if n > 40: return J(409, {'error': 'could not choose an id'})
    col = '#' + ''.join(secrets.choice('3456789abc') for _ in range(6))
    b = {'id': bid, 'name': nm, 'zone': 'Open space', 'color': col, 'staffList': [{'name': nm}], 'note': 'Custom agent', 'custom': True, 'tenant': T}
    await XB.insert_one(dict(b)); add_bot(b)
    await MA.update_one({'staff': nm}, {'$set': {'staff': nm, 'model': model}}, upsert=True)
    key = await mint_key(bid)
    broadcast('activity', await activity(T, True), T)
    return J(201, {'ok': True, 'bot': {k: b[k] for k in ('id', 'name', 'zone', 'color', 'tenant', 'custom')}, 'key': key, 'setup': setup_text(b, T, key)})
DEFAULT_STAFF = {'name': 'Business Owner', 'staff': 'Alex', 'color': '#b388eb', 'note': 'Runs the business with you', 'model': 'm1'}
async def seed_default_staff(T, staff_name=''):
    """A new workspace starts with one AI staff: the Business Owner (Alex, or the name chosen at setup), the boss: it may create and fire
    other agents (agent-team) and cannot be fired. Once only (the tenant is marked). No API key is minted until it is connected."""
    if not await TEN.find_one_and_update({'id': T, 'default_staff': {'$exists': False}}, {'$set': {'default_staff': now_ms()}}): return None
    if any(BOT_T.get(b['id']) == T for b in BOTS): return None
    d = DEFAULT_STAFF; who = re.sub(r'\s+', ' ', CTRL.sub('', str(staff_name or ''))).strip()[:40] or d['staff']
    base = (re.sub(r'[^a-z0-9]+', '-', who.lower()).strip('-')[:20] or 'alex') + '-' + re.sub(r'[^a-z0-9-]', '', T)[:20]; bid, k = base, 2
    while bid in BOT_T or bid in ARCH: bid = f'{base}-{k}'; k += 1
    b = {'id': bid, 'name': d['name'], 'zone': 'Open space', 'color': d['color'], 'staffList': [{'name': who}], 'note': d['note'], 'custom': True, 'default': True, 'tenant': T}
    await XB.insert_one(dict(b)); add_bot(b)
    await MA.update_one({'staff': who}, {'$setOnInsert': {'staff': who, 'model': d['model']}}, upsert=True)
    return b
async def reset_brains(A, T):
    """The Brain Pool brains Reset may delete: this workspace's own (not a Palverse Agent's on a computer), used by no agent elsewhere."""
    out = []
    async for b in SWR.P(A).find({'tenant_id': T}, {'id': 1, 'name': 1, 'type': 1, 'local_device': 1}):
        if b.get('local_device'): continue  # removed in Palverse Agent on that computer
        if await SWR.W(A).find_one({'brain.ref': b['id'], 'tenant_id': {'$ne': T}}): continue  # shared with another workspace that uses it
        out.append(b)
    return out


async def reset_preview(T, role, email):
    """GET /api/tenant/reset: what Reset settings removes, item by item (the popup asks to tick each one), and the brains it may delete."""
    if role not in ('owner', 'admin') and email != OWNER_EMAIL: return J(403, {'error': 'workspace owner or admin only'})
    A = sys.modules[__name__]; items = []
    pl = lambda n, one, many=None: f'{n} {one if n == 1 else (many or one + "s")}'
    keep = next((b for b in tbots(T) if b.get('default')), None)
    gone = [(b.get('staffList') or [{}])[0].get('name') or b.get('name') or b['id'] for b in tbots(T) if b is not keep]
    if gone: items.append({'id': 'agents', 'label': f'{pl(len(gone), "agent")} fired: ' + ', '.join(gone[:12]) + ('…' if len(gone) > 12 else '')})
    bots = [((w.get('channel') or {}).get('bot_username') or '?') async for w in SWR.W(A).find({'tenant_id': T, 'channel.type': {'$exists': True}}, {'channel': 1})]
    if bots: items.append({'id': 'channels', 'label': 'Telegram ' + pl(len(bots), 'bot') + ' disconnected: ' + ', '.join('@' + x for x in bots)})
    wids = [w['id'] async for w in SWR.W(A).find({'tenant_id': T}, {'id': 1})]
    if (k := await SWR.C(A).count_documents({'wid': {'$in': wids}})): items.append({'id': 'chats', 'label': pl(k, 'linked chat') + ' and in-app chats unlinked (their history is kept)'})
    nm = ((keep or {}).get('staffList') or [{}])[0].get('name') or 'The Business Owner'
    items.append({'id': 'boss', 'label': f'{nm} starts over: no brain, tools, MCPs or options, and new conversations'})
    if (k := await db.agent_automations.count_documents({'tenant_id': T})): items.append({'id': 'automations', 'label': pl(k, 'automation') + ' and webhook deleted' if k == 1 else pl(k, 'automation') + ' and webhooks deleted'})
    import resource_limits as RL
    if (nb := await RL._agent_host(A, T)) is not None:  # the agents' own files on the agent host
        size = f'{nb / 1048576:.1f} MB' if nb >= 1048576 else f'{max(1, nb // 1024)} KB' if nb else 'empty now'
        items.append({'id': 'files', 'label': f'Every agent\'s workspace deleted: its files ({size}), AGENT.md instructions and browser sign-ins'})
    if not SELF_HOSTED: items.append({'id': 'look', 'label': 'office look and departments back to the defaults; setup runs again'})
    brains = [{'id': b['id'], 'name': b.get('name') or b['id']} for b in await reset_brains(A, T)]
    return J(200, {'items': items, 'brains': brains,
                   'kept': 'Issues, chat history, websites, public files, connectors, MCP servers' + ('' if SELF_HOSTED else ', members and billing') + ' are kept.'})


async def reset_workspace(T, role, email, confirm, brains=False):
    """Owner/admin "Reset settings": the workspace goes back to how a new one starts.
    - Channels & brains: every staff's channel is disconnected (Telegram webhook removed), its brain, tools (e.g. Shell), MCP choice,
      automations and chat sessions are cleared.
    - AI staff: every hire is fired and every staff archived (keys revoked), except Alex (Business Owner), who is added if missing.
    - Office look: theme / layout / character style / metrics bar back to the defaults, departments cleared, setup wizard shown again.
    Kept: issues, chat history, websites, files, insights data, members, billing and the workspace MCP servers."""
    if role not in ('owner', 'admin') and email != OWNER_EMAIL: return J(403, {'error': 'workspace owner or admin only'})
    tn = await TEN.find_one({'id': T}, {'_id': 0, 'name': 1})
    if not tn: return J(404, {'error': 'unknown workspace'})
    if _s(confirm, 80).casefold() != str(tn.get('name') or T).strip().casefold(): return J(400, {'error': 'type the workspace name to confirm'})
    A, n = sys.modules[__name__], now_ms(); out = {'channels': 0, 'fired': []}
    try: code, d = await RAG.remote(A, 'DELETE', f'/tenant/{T}/agents', None, 60)  # first the agents' files: refused while one works, then nothing else changes
    except Exception as e: code, d = 0, {'error': type(e).__name__}
    if code == 409: return J(409, {'error': d.get('error') or 'an agent is working: try again when it finishes'})
    if code == 200: out['files'] = d.get('files', 0)
    elif code != 503: print('reset: agent files', T, code, d, flush=True)  # 503: no agent host
    async for w in SWR.W(A).find({'tenant_id': T}):
        ch = (w.get('channel') or {}).get('type')
        if ch in SWR.CHANNELS:
            try: await SWR.CHANNELS[ch].teardown(A, w); out['channels'] += 1
            except Exception as e: print('reset: channel teardown failed', T, w.get('staff'), repr(e), flush=True)
        await SWR.C(A).delete_many({'wid': w['id']})
    await SWR.W(A).delete_many({'tenant_id': T})
    await db.agent_automations.delete_many({'tenant_id': T}); await db.skill_tokens.delete_many({'tenant_id': T})
    keep = next((b for b in tbots(T) if b.get('default')), None)
    for b in [x for x in tbots(T) if x is not keep]:
        bid = b['id']
        await BA.update_one({'bot': bid}, {'$set': {'bot': bid, 'name': b.get('name'), 'tenant': T, 'archived': True, 'at': n, 'by': email, 'reset': True}}, upsert=True)
        await BT.update_many({'bot': bid, 'revoked': False}, {'$set': {'revoked': True, 'revokedAt': n}})
        await INV.update_many({'bot': bid, 'status': 'pending'}, {'$set': {'status': 'revoked', 'revoked_at': n}})
        archive_local(bid); out['fired'].append(bid)
    await TEN.update_one({'id': T}, {'$set': {'settings': await std_settings() | {'updated': n}, **({} if SELF_HOSTED else {'onboarding_pending': True}), 'reset_at': n, 'reset_by': email},
                                     '$unset': {'departments': '', 'onboarding': '', **({} if keep else {'default_staff': ''})}})  # onboarding: the guide starts again
    if not keep: await seed_default_staff(T)
    if brains:  # also the Brain Pool (the popup's optional item): its saved sign-ins go with it
        out['brains'] = [b['id'] for b in await reset_brains(A, T)]
        if out['brains']: await SWR.P(A).delete_many({'id': {'$in': out['brains']}, 'tenant_id': T})
    print('workspace reset', T, 'fired', len(out['fired']), 'channels', out['channels'], flush=True)
    broadcast('activity', await activity(T, True), T)
    return J(200, {'ok': True, **out})
async def rename_bot(b, T, name=None, staff=None):
    """Rename an agent: name = its role/bot name, staff = the person shown in the office (staffList[0]). Kept in the profile (BP), re-applied at start."""
    bid = b['id']; nm = _s(name, 60); st = _s(staff, 60); pr = {}
    if nm: pr['name'] = nm
    if st and b.get('staffList'): pr['staff0'] = st
    if not pr: return J(400, {'error': 'need name and/or staff'})
    old0 = (b.get('staffList') or [{}])[0].get('name')
    xs = {k: v for k, v in (('name', nm), ('staffList.0.name', st if b.get('staffList') else '')) if v}
    await BP.update_one({'bot': bid}, {'$set': {'bot': bid, **pr}}, upsert=True); await XB.update_one({'id': bid}, {'$set': xs})
    apply_profile({'bot': bid, **pr}); new0 = (b.get('staffList') or [{}])[0].get('name')
    if old0 and new0 and old0 != new0:
        m = await MA.find_one({'staff': old0})
        if m: await MA.update_one({'staff': new0}, {'$set': {'staff': new0, 'model': m['model']}}, upsert=True)
    broadcast('activity', await activity(T, True), T); broadcast('issues', {'ts': now_ms()}, T)
    return J(200, {'ok': True, 'bot': {k: b.get(k) for k in ('id', 'name', 'zone')} | {'staff': [x.get('name') for x in b.get('staffList', [])]}})
async def rename_staff(T, role, email, bid, o):
    """Workspace owner/admin renames one of this workspace's agents (AI Staffs → Edit → Agent Settings)."""
    if role not in ('owner', 'admin') and email != OWNER_EMAIL: return J(403, {'error': 'workspace owner or admin only'})
    b = next((x for x in BOTS if x['id'] == bid), None)
    if not b or BOT_T.get(bid) != T: return J(404, {'error': 'unknown agent'})
    return await rename_bot(b, T, o.get('name'), o.get('staff'))
async def staff_impact(T, role, email, bid):
    """What deleting an agent costs, in numbers, for the AI Staffs → 🗑️ popup: lose = stops or is not refunded, keep = stays."""
    if role not in ('owner', 'admin') and email != OWNER_EMAIL: return J(403, {'error': 'workspace owner or admin only'})
    b = next((x for x in BOTS if x['id'] == bid), None)
    if not b or BOT_T.get(bid) != T: return J(404, {'error': 'unknown agent'})
    pl = lambda n, one, many=None: f'{one if n == 1 else (many or one + "s")}'
    lose, keep, n = [], [], now_ms()
    kind, hire = 'staff', None
    nm = (b.get('staffList') or [{}])[0].get('name') or b.get('name') or bid  # Luna, not her role
    lose.append({'n': None, 'label': f'{nm} leaves the office and your AI team: no more replies, tasks or reports from it'})
    A = sys.modules[__name__]; w = await SWR.W(A).find_one({'tenant_id': T, 'staff': bid})
    if w and (w.get('brain') or w.get('tools') or w.get('mcp')): lose.append({'n': None, 'label': 'its setup in Agent Settings: brain, tools, MCPs and options'})
    lose.append({'n': None, 'label': 'its Chat and Sessions in Palverse, its instructions (AGENT.md) and its workspace files: no longer shown or opened here'})
    if (k := await BT.count_documents({'bot': bid, 'revoked': False})): lose.append({'n': k, 'label': pl(k, 'API key stops', 'API keys stop') + ' working'})
    if w:
        ch = SWR.view(A, w).get('channel')
        if ch: lose.append({'n': None, 'label': f'Telegram bot @{ch.get("bot_username") or "?"} stops answering'})
        if (k := await SWR.C(A).count_documents({'wid': w['id']})): lose.append({'n': k, 'label': 'linked ' + pl(k, 'chat loses', 'chats lose') + ' this agent'})
    if (k := await db.agent_automations.count_documents({'tenant_id': T, 'staff': bid, 'enabled': {'$ne': False}})): lose.append({'n': k, 'label': 'scheduled ' + pl(k, 'automation stops', 'automations stop')})
    if (k := await INV.count_documents({'bot': bid, 'status': 'pending'})): lose.append({'n': k, 'label': 'pending ' + pl(k, 'invite') + ' cancelled'})
    if (k := await ISS.count_documents({'tenant_id': T, 'assignee': bid})): keep.append({'n': k, 'label': pl(k, 'issue') + ' (history)'})
    if (k := await CHM.count_documents({'tenant_id': T, 'staff': bid})): keep.append({'n': k, 'label': 'chat ' + pl(k, 'message')})
    act = [x['id'] async for x in ISS.find({'tenant_id': T, 'assignee': bid, 'status': {'$in': ['proposed', 'approved', 'open', 'done']}}, {'id': 1})]
    blocked = 'the Business Owner cannot be fired' if b.get('default') or bid == 'brain' else ('reassign its active issues first: ' + ', '.join('#' + str(i) for i in act)) if act else ''
    return J(200, {'bot': bid, 'kind': kind, 'lose': lose, 'keep': keep, 'blocked': blocked})
async def fire_custom_agent(T, role, email, bid):
    """Remove an agent from this workspace only (AI Staffs → Delete). The Business Owner, Alex (brain), is left alone."""
    if role not in ('owner', 'admin') and email != OWNER_EMAIL: return J(403, {'error': 'workspace owner or admin only'})
    b = next((x for x in BOTS if x['id'] == bid), None)
    if not b or BOT_T.get(bid) != T: return J(404, {'error': 'unknown agent'})
    if b.get('default') or bid == 'brain': return J(409, {'error': 'the Business Owner cannot be fired'})
    act =[x['id'] async for x in ISS.find({'tenant_id': T, 'assignee': bid, 'status': {'$in': ['proposed', 'approved', 'open', 'done']}}, {'id': 1})]
    if act: return J(409, {'error': 'reassign its active issues first: ' + ', '.join('#' + str(i) for i in act)})
    await BA.update_one({'bot': bid}, {'$set': {'bot': bid, 'name': b.get('name'), 'tenant': T, 'archived': True, 'at': now_ms(), 'by': email}}, upsert=True)
    await BT.update_many({'bot': bid, 'revoked': False}, {'$set': {'revoked': True, 'revokedAt': now_ms()}})
    await INV.update_many({'bot': bid, 'status': 'pending'}, {'$set': {'status': 'revoked', 'revoked_at': now_ms()}})
    archive_local(bid)
    broadcast('activity', await activity(T, True), T)
    return J(200, {'ok': True, 'archived': bid})
# ---- v62: early-access signups + email sender abstraction ----
EMAIL_MODE = os.environ.get('PV_EMAIL_MODE', 'manual')  # 'manual' = compose only; any real provider must be approved by Captain first
async def send_email(to, subject, body):
    """Sender abstraction. Only 'manual' is implemented: nothing leaves the server, the composed mail is returned for Copy / mailto."""
    if EMAIL_MODE != 'manual': print('email mode', EMAIL_MODE, 'not implemented; falling back to manual', flush=True)
    return {'mode': 'manual', 'sent': False, 'to': to, 'subject': subject, 'body': body}
TEAM_SIZES = ('1-5', '6-20', '21-50', '50+'); ea_tries: dict = {}
EMAIL_RE = re.compile(r'[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}')
def slugify(x): return (re.sub(r'[^a-z0-9]+', '-', x.lower()).strip('-')[:40].strip('-')) or 'team'
async def admin_api(req, p, method, email, T, TS):
    parts = p.split('/')  # ['', 'api', 'admin', x, id, y]
    if p == '/api/admin/tenant' and method == 'PATCH':  # v60: current tenant's logo_url (flag) / display name
        o = await jbody(req); o = o if isinstance(o, dict) else {}; st = {}
        if 'logo_url' in o:
            u = str(o.get('logo_url') or '').strip()
            if u and not (re.fullmatch(r'/assets/[\w./-]{1,120}', u) or re.fullmatch(r'https://[\w.-]+/[^\s"<>]{0,300}', u)) or '..' in u: return J(400, {'error': 'logo_url must be /assets/... or https://...'})
            st['logo_url'] = u
        if 'name' in o:
            nm = _s(o.get('name') or '', 60).strip()
            if not nm: return J(400, {'error': 'name required'})
            st['name'] = nm
        if not st: return J(400, {'error': 'nothing to change (logo_url, name)'})
        await TEN.update_one({'id': T}, {'$set': st}); return J(200, {'ok': True, 'tenant': T, **st})
    if len(parts) == 5 and parts[3] == 'bots' and method in ('PATCH', 'DELETE'):
        bid = parts[4]; b = next((x for x in BOTS if x['id'] == bid), None)
        if not b: return J(404, {'error': 'unknown bot'})
        bt = BOT_T[bid]
        if bt not in [x['id'] for x in TS]: return J(403, {'error': 'not your tenant'})
        if method == 'PATCH':
            o = await jbody(req) or {}; o = o if isinstance(o, dict) else {}
            return await rename_bot(b, bt, o.get('name'), o.get('staff'))
        if bid == 'brain': return J(409, {'error': 'Alex (brain) is the default assignee for approvals and cannot be removed'})
        act = [x['id'] async for x in ISS.find({'tenant_id': bt, 'assignee': bid, 'status': {'$in': ['proposed', 'approved', 'open', 'done']}}, {'id': 1})]
        if act: return J(409, {'error': f'reassign its active issues first: ' + ', '.join('#' + str(i) for i in act), 'issues': act})
        await BA.update_one({'bot': bid}, {'$set': {'bot': bid, 'name': b.get('name'), 'tenant': bt, 'archived': True, 'at': now_ms(), 'by': email}}, upsert=True)
        await BT.update_many({'bot': bid, 'revoked': False}, {'$set': {'revoked': True, 'revokedAt': now_ms()}})
        await INV.update_many({'bot': bid, 'status': 'pending'}, {'$set': {'status': 'revoked', 'revoked_at': now_ms()}})
        archive_local(bid); print('bot archived', bid, flush=True)
        broadcast('activity', await activity(bt, True), bt); broadcast('issues', {'ts': now_ms()}, bt)
        return J(200, {'ok': True, 'archived': bid})
    if len(parts) >= 6 and parts[3] == 'bots':
        bid = parts[4]; b = next((x for x in BOTS if x['id'] == bid), None)
        if not b: return J(404, {'error': 'unknown bot'})
        if parts[5] == 'key' and method == 'GET':
            d = await BT.find_one({'bot': bid, 'revoked': False}, sort=[('created', -1)])
            key = dec_key(d['enc']) if d and d.get('enc') else None
            return J(200, {'bot': bid, 'tenant': BOT_T[bid], 'hasKey': bool(d), 'key': key, 'setup': setup_text(b, BOT_T[bid], key) if key else None})
        if parts[5] == 'key' and method == 'POST':
            key = await mint_key(bid); print('key regenerated', bid, flush=True)
            return J(201, {'bot': bid, 'tenant': BOT_T[bid], 'hasKey': True, 'key': key, 'setup': setup_text(b, BOT_T[bid], key)})
    if p == '/api/admin/invites' and method == 'GET':
        q = {'status': 'pending', 'expires': {'$gt': now_ms()}}
        bot = req.query_params.get('bot')
        if bot: q['bot'] = bot
        return J(200, {'invites': [{k: x.get(k) for k in ('id', 'bot', 'email', 'tenant_id', 'created', 'expires')} async for x in INV.find(q).sort('created', -1)]})
    if p == '/api/admin/invites' and method == 'POST':
        o = await jbody(req) or {}; em = _s(o.get('email'), 254).lower(); bid = o.get('bot')
        if not EMAIL_RE.match(em or ''): return J(400, {'error': 'valid email required'})
        if bid not in BOT_T: return J(404, {'error': 'unknown bot'})
        ct = secrets.token_urlsafe(24); iid = secrets.token_hex(6); n = now_ms()
        await INV.insert_one({'id': iid, 'hash': hashlib.sha256(ct.encode()).hexdigest(), 'bot': bid, 'tenant_id': BOT_T[bid], 'email': em, 'by': email, 'status': 'pending', 'created': n, 'expires': n + INV_TTL})
        return J(201, {'id': iid, 'bot': bid, 'email': em, 'link': f'{BASE}/claim/{ct}', 'expires': n + INV_TTL})
    if p.startswith('/api/admin/invites/') and method == 'DELETE':
        r = await INV.update_one({'id': parts[4], 'status': 'pending'}, {'$set': {'status': 'revoked', 'revoked_at': now_ms()}})
        return J(200 if r.modified_count else 404, {'revoked': r.modified_count})
    if p == '/api/admin/staff' and method == 'POST':
        o = await jbody(req) or {}; nm = _s(o.get('name'), 60); tn = o.get('tenant') or T; zone = _s(o.get('zone'), 40) or 'Open space'; model = o.get('model') or 'm1'
        if not nm: return J(400, {'error': 'name required'})
        if tn not in [x['id'] for x in TS]: return J(403, {'error': 'unknown tenant'})
        if model not in ('m1', 'f1'): return J(400, {'error': 'model must be m1 or f1'})
        bid = _s(o.get('id'), 30).lower() or re.sub(r'[^a-z0-9]+', '-', nm.lower()).strip('-')[:24]
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,29}', bid or ''): return J(400, {'error': 'bad id'})
        if bid in BOT_T or bid in ARCH: return J(409, {'error': 'id already exists' + (' (archived)' if bid in ARCH else '')})
        col = '#' + ''.join(secrets.choice('3456789abc') for _ in range(6))
        b = {'id': bid, 'name': nm, 'zone': zone, 'color': col, 'staffList': [{'name': nm}], 'note': '', 'tenant': tn}
        await XB.insert_one(dict(b)); add_bot(b)
        await MA.update_one({'staff': nm}, {'$set': {'staff': nm, 'model': model}}, upsert=True)
        broadcast('activity', await activity(tn, True), tn)
        return J(201, {'ok': True, 'bot': b})
    return J(404, {'error': 'not found'})

# ---- v67: bot managers + tenant chat (members post as bots they manage; bots post as themselves) ----
CHAT_RL: dict = {}
CTRL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]')
def chat_rate(key):
    n = now_ms(); t = [x for x in CHAT_RL.get(key, []) if n - x < 60000]
    if len(t) >= 12: CHAT_RL[key] = t; return False
    t.append(n); CHAT_RL[key] = t; return True
async def managers(T): return {d['bot']: d.get('manager_email') or '' async for d in BMG.find({'tenant_id': T}, {'_id': 0})}
async def chat_task(T, bot, bname, txt, email, nm, st, cid, files=None, *, telegram_key=None, images=None):
    """v148: Issue from a chat @mention: Approved when an owner/admin wrote it, else Pending (proposed) awaiting approval."""
    tv = None; u = await VER.find_one({'status': 'current', 'tenant_id': T}) or await VER.find_one({'status': 'upcoming', 'tenant_id': T}, sort=[('order', 1)])
    if u: tv = u['name']
    r = await CNT.find_one_and_update({'_id': 'issues'}, {'$inc': {'seq': 1}}, upsert=True, return_document=ReturnDocument.AFTER); n = now_ms()
    actor = actor_of(('owner', email, T)); title = re.sub(r'\s+', ' ', txt)[:160]
    origin = 'Telegram' if telegram_key else 'chat'
    h = [{'ts': n, 'by': actor, 'kind': 'status', 'to': 'proposed', 'text': f'created from {origin} #{cid} by {nm}'}]
    if st == 'approved': h.append({'ts': n, 'by': actor, 'kind': 'status', 'to': 'approved', 'text': f'auto-approved (owner/admin) → {bot}'})
    d = {'id': r['seq'], 'tenant_id': T, 'product': DEF_PRODUCT if T == DEF_T and DEF_PRODUCT else (await TEN.find_one({'id': T}) or {}).get('name', T), 'type': 'feature', 'title': title,
         'description': f'From chat by {nm} ({email}):\n\n{txt}', 'raised_by': actor, 'priority': 'med', 'target_version': tv, 'assignee': bot, 'status': st,
         'source': {'telegram': cid} if telegram_key else {'chat': cid}, 'created': n, 'updated': n, 'history': h}
    if telegram_key: d['_id'] = telegram_key
    if files: d['files'] = await store_files(files, T, d['id'])  # v230: reference files attached in chat
    if images: d['images'] = images  # already stored (store_image)
    try:
        await ISS.insert_one(dict(d))
    except DuplicateKeyError:
        existing = await ISS.find_one({'_id': telegram_key, 'tenant_id': T}) if telegram_key else None
        if existing: return existing['id']
        raise
    broadcast('issues', {'ts': n}, T)
    if not telegram_key:  # from the team chat: the agent hears of it in its own chat (from Telegram it is already there)
        import agent_issues as AIS
        AIS.spawn(sys.modules[__name__], T, {**d, 'assignee': None}, d, actor)
    return d['id']
async def chat_api(req, p, method, who, role=None):
    """who: ('owner', email, T) for signed-in members (role = membership role) | ('bot', id, T) | ('master', None, T)."""
    T = who[2]; IDS = tids(T); kind = who[0]
    if p == '/api/botmgr' and method == 'GET':
        if kind != 'owner': return J(403, {'error': 'members only'})
        mg = await managers(T); mine = [b for b in IDS if mg.get(b) == who[1]]  # v71: only bots you manage (owner too)
        adm = role in ('owner', 'admin'); cl = {}
        if adm:
            async for x in db.bot_clients.find({'bot': {'$in': IDS}}, {'_id': 0}): cl[x['bot']] = {k: x.get(k) for k in ('client', 'ua', 'ip', 'ts')}
        return J(200, {'managers': {b: mg.get(b, '') for b in IDS}, 'mine': mine, **({'clients': cl} if adm else {})})
    if p.startswith('/api/botmgr/') and method in ('PUT', 'POST'):
        if kind != 'owner' or role != 'owner': return J(403, {'error': 'workspace owner only'})
        bid = p.split('/')[3] if len(p.split('/')) > 3 else ''
        if bid not in IDS: return J(404, {'error': 'unknown bot'})
        o = await jbody(req) or {}; em = _s(o.get('email') if isinstance(o, dict) else '', 254).lower()
        if em and not await MEM.find_one({'tenant_id': T, 'email': em, 'status': {'$in': ['active', 'invited']}}): return J(400, {'error': 'not a member of this workspace'})
        await BMG.update_one({'tenant_id': T, 'bot': bid}, {'$set': {'manager_email': em, 'updated': now_ms(), 'by': actor_of(who)}}, upsert=True)
        asyncio.create_task(push_presence(T)); return J(200, {'ok': True, 'bot': bid, 'manager_email': em})
    if p == '/api/chat' and method == 'GET':
        q = dict(x.split('=', 1) for x in str(req.url.query or '').split('&') if '=' in x)
        try: since = int(float(q.get('since') or 0))
        except ValueError: since = 0
        lim = 50 if since else 100
        rows = await CHAT.find({'tenant_id': T, 'ts': {'$gt': since}}, {'_id': 0, 'tenant_id': 0}).sort('id', -1).limit(lim).to_list(lim)
        return J(200, {'messages': rows[::-1], 'now': now_ms(), 'online': await online_bots(T)})
    if p == '/api/chat' and method == 'POST':
        o = await jbody(req, CHAT_BODY)
        if not isinstance(o, dict): return J(400, {'error': 'json body required'})
        if kind == 'bot': bid, via = who[1], ''
        elif kind == 'owner': bid, via = '', who[1]  # v148: humans always chat as themselves (no more 'chat as bot')
        else: return J(403, {'error': 'bot token required'})
        txt = CTRL.sub('', str(o.get('text') or '')).strip()[:1000]
        if not txt: return J(400, {'error': 'text required (max 1000 chars)'})
        if not chat_rate(T + ':' + (via or bid)): return J(429, {'error': 'too many messages, slow down'})
        names = {b['id']: b.get('name') or b['id'] for b in tbots(T)}
        men = [b for b, n in names.items() if re.search(r'@(' + re.escape(b) + '|' + re.escape(n.split()[0]) + r')\b', txt, re.I)][:5]
        fenc = []
        if o.get('files'):  # v230: reference files ride along only with an @staff task from a member
            if kind != 'owner' or not men: return J(400, {'error': 'attach files only when you @tag a staff member'})
            fenc, err = parse_files(o, CHAT_FILE_N, CHAT_FILE_EXT)
            if err: return J(400, {'error': err})
        if kind == 'owner' and men and (nb := await plan_block(T, 'issues_day', len(men))): return nb  # v212: each @mention is a new issue
        r = await CNT.find_one_and_update({'_id': 'chat'}, {'$inc': {'seq': 1}}, upsert=True, return_document=ReturnDocument.AFTER)
        if kind == 'owner':  # v148: member message; each @agent mention becomes an Issue assigned to that agent
            mm = await MEM.find_one({'tenant_id': T, 'email': via}) or {}; nm = mm.get('name') or via.split('@')[0]
            st = 'approved' if role in ('owner', 'admin') else 'proposed'; asg = []
            for b in men: asg.append({'bot': b, 'issue_id': await chat_task(T, b, names.get(b, b), txt, via, nm, st, r['seq'], fenc), 'status': st})
            m = {'id': r['seq'], 'tenant_id': T, 'kind': 'user', 'user': via, 'name': nm, 'bot': '', 'text': txt, 'via': via, 'mentions': men, 'assigned': asg, 'ts': now_ms()}
            if fenc and asg:  # shown in chat; opened through the first assigned issue's copy
                d0 = await ISS.find_one({'id': asg[0]['issue_id'], 'tenant_id': T}, {'_id': 0, 'files': 1}) or {}
                m['files'] = [{**f, 'issue': asg[0]['issue_id']} for f in d0.get('files') or []]
            await CHAT.insert_one(dict(m)); m.pop('tenant_id'); broadcast('chat', m, T)
            for x in asg: await iss_event(x['bot'], 'message', f'{nm} assigned task #{x["issue_id"]} to {names.get(x["bot"], x["bot"])}', T)
            return J(201, {'ok': True, 'message': m})
        m = {'id': r['seq'], 'tenant_id': T, 'bot': bid, 'text': txt, 'via': via, 'mentions': men, 'ts': now_ms()}
        await CHAT.insert_one(dict(m)); m.pop('tenant_id'); broadcast('chat', m, T)
        return J(201, {'ok': True, 'message': m})
    if p.startswith('/api/chat/') and method == 'DELETE':
        try: i = int(p.split('/')[3])
        except Exception: return J(404, {'deleted': 0})
        d = await CHAT.find_one({'id': i, 'tenant_id': T})
        if not d: return J(404, {'deleted': 0})
        if not ((kind == 'owner' and (d.get('user') or d.get('via')) == who[1]) or (kind == 'bot' and d.get('bot') == who[1] and not d.get('via'))): return J(403, {'error': 'not allowed'})
        await CHAT.delete_one({'id': i, 'tenant_id': T}); broadcast('chat_del', {'id': i}, T); return J(200, {'deleted': 1})
    return None

def actor_of(who):
    if who[0] == 'owner': return 'captain' if who[1] == OWNER_EMAIL else who[1]
    return who[1] or 'master'
EMAIL_RE = re.compile(r'^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$')
async def user_tenants(email):
    ms = [m async for m in MEM.find({'email': email, 'status': {'$in': ['active', 'invited']}}, {'_id': 0})]
    tn = {t['id']: t async for t in TEN.find({'id': {'$in': [m['tenant_id'] for m in ms]}}, {'_id': 0})}
    return [{'id': m['tenant_id'], 'name': tn[m['tenant_id']]['name'], 'role': m['role'], 'logo_url': tn[m['tenant_id']].get('logo_url') or '', 'settings': tn[m['tenant_id']].get('settings') or {}, 'onboarding_pending': bool(tn[m['tenant_id']].get('onboarding_pending')), 'suspended': bool(tn[m['tenant_id']].get('suspended'))} for m in ms if m['tenant_id'] in tn]
async def members_api(req, p, method, email, T, role):
    if p == '/api/members' and method == 'GET':
        return J(200, {'tenant': T, 'members': [m async for m in MEM.find({'tenant_id': T}, {'_id': 0}).sort('email', 1)]})
    if p == '/api/members' and method == 'POST':
        if role != 'owner': return J(403, {'error': 'only the tenant owner can invite'})
        o = await jbody(req) or {}; em = _s(o.get('email'), 254).lower()
        if not EMAIL_RE.match(em): return J(400, {'error': 'valid email required'})
        if await MEM.find_one({'tenant_id': T, 'email': em}): return J(409, {'error': 'already a member or invited'})
        if (nb := await plan_block(T, 'members')): return nb  # v212
        m = {'tenant_id': T, 'email': em, 'role': 'member', 'invited_by': email, 'status': 'invited', 'created': now_ms()}
        await MEM.insert_one(dict(m))
        if PASSWORD_LOGIN:  # a one-time link to set their password (7 days); Google sign-in, when it is set up, works without it
            import accounts as ACC
            if not await ACC.users(sys.modules[__name__]).find_one({'email': em}): m['invite_link'] = await ACC.invite_link(sys.modules[__name__], em, email)
        return J(201, m)
    if p.startswith('/api/members/') and method == 'DELETE':
        if role != 'owner': return J(403, {'error': 'only the tenant owner can remove members'})
        em = unquote(p.split('/', 3)[3]).lower(); m = await MEM.find_one({'tenant_id': T, 'email': em})
        if not m: return J(404, {'error': 'no such member'})
        if m['role'] == 'owner': return J(409, {'error': 'cannot remove the owner'})
        await MEM.delete_one({'tenant_id': T, 'email': em}); return J(200, {'deleted': 1})
    return None

def _sbx(method, path, body, raw, cfg=None, label='service', timeout=40):  # HTTP to one of Palverse's services (the channel readers)
    import urllib.error
    rq = urllib.request.Request(cfg['url'].rstrip('/') + path, method=method, data=None if body is None else dumps(body).encode(),
                                headers={'authorization': 'Bearer ' + cfg['token'], 'content-type': 'application/json'})
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r: d = r.read(); return r.status, d if raw else json.loads(d or b'{}'), r.headers.get('content-type')
    except urllib.error.HTTPError as e:
        d = e.read()
        try: return e.code, json.loads(d), None
        except Exception: return e.code, {'error': f'{label} error {e.code}'}, None
    except Exception: return 503, {'error': f'{label} is unreachable right now'}, None
# ---- 2026-12-14: AI staff are Tools of agents ----
# The Website Builder, Customer Insights, Video Maker and Video Transcriber are workspace apps (turned on with their hire docs; no
# agent is created for them any more) and tools any agent can be given (staff_wiring brain.tools). Agents hired before (Wren, Iris,
# Juno...) stay as ordinary agents. The Facebook Post Writer is retired. Websites: each has one owner agent (site.owner), the only
# one that edits and publishes it; a site without one belongs to the workspace's former Website Builder (its hire's bot).
APP_TOOLS = {'sitebuilder': ['website'], 'insights': ['insights'], 'videomaker': ['video-maker', 'images', 'speech'], 'transcripts': ['transcriber']}
async def tool_agents(T, tool):
    """The agents of T that were given `tool`, sorted."""
    return sorted({w['staff'] async for w in db.staff_wiring.find({'tenant_id': T, 'brain.tools': tool}, {'staff': 1}) if BOT_T.get(w.get('staff')) == T})
def bot_name(bid):
    b = next((x for x in BOTS if x['id'] == bid), None) or {}
    return ((b.get('staffList') or [{}])[0].get('name')) or b.get('name') or bid
async def tenant_agents(T):
    """The workspace's agents for "give the tool to" pickers: id, name, whether a brain is bound (tools need one)."""
    out = []
    for b in tids(T):
        w = await db.staff_wiring.find_one({'tenant_id': T, 'staff': b}, {'brain': 1})
        out.append({'id': b, 'name': bot_name(b), 'brain': bool(((w or {}).get('brain') or {}).get('ref')), 'tools': ((w or {}).get('brain') or {}).get('tools') or []})
    return out
async def grant_tool(T, staff, tool):
    """Give an agent a tool (the platform's catalog check is skipped: app tools are Palverse's own). False when it has no brain."""
    r = await db.staff_wiring.update_one({'tenant_id': T, 'staff': staff, 'brain.ref': {'$exists': True}}, {'$addToSet': {'brain.tools': tool}})
    return bool(r.matched_count)

TG_ISSUE_KEY = re.compile(r'telegram:(sw_[0-9a-f]{16}):(-?\d{1,20}):\d+')


# v105: per-staff mailboxes (IMAP read + drafts; sending stays OFF until the owner approves).
# Mapping tenant -> staff (bot id) -> credentials file /secrets/mail/<file>.env (MAIL_USER, MAIL_PASS). Never returned by any API.
# Extra/override entries: /secrets/mail/mailboxes.json  {"<tenant>": {"<bot>": {"file": "...", "address": "...", "agent_send_enabled": false}}}
# v106: owners/admins send from the UI; staff/master tokens send only when agent_send_enabled is true.
import imaplib, email as _em, email.policy as _ep, email.utils as _eu, html as _html
try: MAIL_DEF = json.load(open(f'{SEC}/mail/default.json', encoding='utf-8'))  # {tenant: {staff: {file, address, name, imap, smtp, agent_send_enabled}}}
except Exception: MAIL_DEF = {}
def mail_cfg():
    c = {t: {b: dict(v) for b, v in m.items()} for t, m in MAIL_DEF.items()}
    try:
        with open('/secrets/mail/mailboxes.json') as fh: x = json.load(fh)
        for t, m in (x or {}).items():
            for b, v in (m or {}).items(): c.setdefault(t, {}).setdefault(b, {}).update(v or {})
    except FileNotFoundError: pass
    except Exception as e: print('mailboxes.json:', e, flush=True)
    return c
def mail_creds(box):
    if box.get('acct'): return box.get('user') or box.get('address'), (dec_key(box['pass_enc']) if box.get('pass_enc') else '')  # connected in Agent Settings
    f = re.sub(r'[^a-z0-9_-]', '', str(box.get('file') or ''))
    d = {}
    with open(f'/secrets/mail/{f}.env') as fh:
        for ln in fh:
            if '=' in ln and not ln.lstrip().startswith('#'): k, v = ln.rstrip('\n').split('=', 1); d[k.strip()] = v.strip().strip('"').strip("'")
    return d.get('MAIL_USER') or box.get('address'), d.get('MAIL_PASS') or ''
def _imap(box):
    u, pw = mail_creds(box); return TACC.imap_open(box, u, pw)  # port, password or XOAUTH2 (Google/Microsoft sign-in)
def _q(f): return '"' + str(f).replace('\\', '').replace('"', '') + '"'
def _dec(v):
    try: return str(_em.header.make_header(_em.header.decode_header(v or '')))
    except Exception: return str(v or '')
def _folders(m):
    out = []
    for ln in (m.list()[1] or []):
        s = ln.decode(errors='replace'); fl = re.match(r'\(([^)]*)\)', s); nm = re.search(r'\)\s+(?:"[^"]*"|NIL)\s+"?(.+?)"?\s*$', s)
        if nm: out.append({'name': nm.group(1), 'flags': fl.group(1) if fl else ''})
    return out
def _drafts(m):
    fs = _folders(m)
    for f in fs:
        if '\\Drafts' in f['flags']: return f['name']
    for f in fs:
        if f['name'].split('.')[-1].split('/')[-1].lower() == 'drafts': return f['name']
    return 'INBOX.Drafts'
def _sel(m, folder, ro=True):
    t, d = m.select(_q(_u7enc(_u7dec(str(folder)))), readonly=ro)  # 'Sales & Marketing' or its wire form 'Sales &- Marketing'
    if t != 'OK': raise ValueError('no such folder')
    return int(d[0] or 0)
def mail_list(box, folder, page, size, unread):
    m = _imap(box)
    try:
        total = _sel(m, folder); uids = m.uid('search', None, 'UNSEEN' if unread else 'ALL')[1][0].split(); uids.reverse()
        pick = uids[(page - 1) * size: page * size]; msgs = []
        if pick:
            t, d = m.uid('fetch', b','.join(pick), '(UID FLAGS RFC822.SIZE BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)])')
            for it in d:
                if not isinstance(it, tuple): continue
                meta = it[0].decode(errors='replace'); h = _em.message_from_bytes(it[1])
                uid = re.search(r'UID (\d+)', meta); fl = re.search(r'FLAGS \(([^)]*)\)', meta); sz = re.search(r'RFC822\.SIZE (\d+)', meta)
                try: ts = int(_eu.parsedate_to_datetime(h.get('date')).timestamp() * 1000)
                except Exception: ts = None
                msgs.append({'uid': int(uid.group(1)) if uid else None, 'from': _dec(h.get('from')), 'to': _dec(h.get('to')), 'subject': _dec(h.get('subject')), 'date': ts,
                             'unread': '\\Seen' not in (fl.group(1) if fl else ''), 'size': int(sz.group(1)) if sz else None})
            msgs.sort(key=lambda x: -(x['uid'] or 0))
        return {'folder': folder, 'total': total, 'matching': len(uids), 'page': page, 'size': size, 'messages': msgs}
    finally:
        try: m.logout()
        except Exception: pass
_BAD = re.compile(r'<(script|style|iframe|object|embed|form|head|link|meta|base|svg|math)\b.*?(</\1\s*>|$)', re.I | re.S)
def mail_clean_html(h):
    h = _BAD.sub('', h); h = re.sub(r'<(/?)(script|style|iframe|object|embed|form|link|meta|base|input|button|textarea|select)\b[^>]*>', '', h, flags=re.I)
    h = re.sub(r'\s(on\w+|style|srcset|formaction|background)\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>]+)', '', h, flags=re.I)
    h = re.sub(r'\s(href|src)\s*=\s*("\s*(javascript|vbscript|data):[^"]*"|\'\s*(javascript|vbscript|data):[^\']*\'|(javascript|vbscript|data):[^\s>]+)', ' \\1="#"', h, flags=re.I)
    h = re.sub(r'<img\b[^>]*>', '[image]', h, flags=re.I)  # no remote images (tracking pixels)
    return h
def mail_read(box, folder, uid, mark):
    m = _imap(box)
    try:
        _sel(m, folder, ro=not mark); t, d = m.uid('fetch', str(uid).encode(), '(FLAGS BODY.PEEK[])')
        raw = next((x[1] for x in d if isinstance(x, tuple)), None)
        if raw is None: return None
        msg = _em.message_from_bytes(raw, policy=_ep.default); text = html = None; att = []
        for part in msg.walk():
            if part.is_multipart(): continue
            fn = part.get_filename(); ct = part.get_content_type()
            if fn or part.get_content_disposition() == 'attachment': att.append({'name': _dec(fn or 'attachment'), 'type': ct, 'size': len(part.get_payload(decode=True) or b'')}); continue
            try: body = part.get_content()
            except Exception: body = (part.get_payload(decode=True) or b'').decode(errors='replace')
            if ct == 'text/plain' and text is None: text = body
            elif ct == 'text/html' and html is None: html = body
        if mark: m.uid('store', str(uid).encode(), '+FLAGS', '(\\Seen)')
        try: ts = int(_eu.parsedate_to_datetime(msg.get('date')).timestamp() * 1000)
        except Exception: ts = None
        try: labels = _gm_labels(m, uid) if _is_gmail(m) else None  # Gmail: its labels
        except Exception: labels = None
        return {'uid': uid, 'folder': folder, 'labels': labels, 'from': _dec(msg.get('from')), 'to': _dec(msg.get('to')), 'cc': _dec(msg.get('cc')), 'subject': _dec(msg.get('subject')), 'date': ts,
                'text': (text if text is not None else _html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'(?is)<(style|script)\b.*?</\1>', '', html or ''))).strip())[:200000], 'html': mail_clean_html(html)[:400000] if html else None, 'attachments': att}
    finally:
        try: m.logout()
        except Exception: pass
def mail_flag(box, folder, uid, seen):
    m = _imap(box)
    try: _sel(m, folder, ro=False); t, _ = m.uid('store', str(uid).encode(), '+FLAGS' if seen else '-FLAGS', '(\\Seen)'); return t == 'OK'
    finally:
        try: m.logout()
        except Exception: pass
def mail_draft(box, o):
    from email.message import EmailMessage
    u, _ = mail_creds(box); e = EmailMessage(); e['From'] = _eu.formataddr((box.get('name') or '', u))
    for k in ('to', 'cc'):
        if o.get(k): e[k.capitalize()] = _s(o[k], 1000).replace('\n', ' ')
    e['Subject'] = _s(o.get('subject'), 300).replace('\n', ' '); e['Date'] = _eu.formatdate(localtime=True); e['Message-ID'] = _eu.make_msgid(domain=u.split('@')[-1])
    e.set_content(str(o.get('body') or '')[:100000]); mail_attach(e, o); m = _imap(box)
    try:
        f = _drafts(m); t, d = m.append(_q(f), '(\\Draft \\Seen)', imaplib.Time2Internaldate(time.time()), e.as_bytes())
        if t != 'OK': raise RuntimeError('append failed')
        uid = re.search(rb'APPENDUID \d+ (\d+)', d[0] or b'')
        return {'ok': True, 'folder': f, 'uid': int(uid.group(1)) if uid else None}
    finally:
        try: m.logout()
        except Exception: pass
def mail_del_draft(box, uid):
    m = _imap(box)
    try:
        f = _drafts(m); _sel(m, f, ro=False); t, d = m.uid('fetch', str(uid).encode(), '(FLAGS)')
        if not d or d[0] is None: return False
        m.uid('store', str(uid).encode(), '+FLAGS', '(\\Deleted)'); m.expunge(); return True
    finally:
        try: m.logout()
        except Exception: pass
# Gmail labels over IMAP (X-GM-EXT-1): labels are folders by name; X-GM-LABELS adds/removes them; archive = drop \Inbox
class MailLabelError(ValueError): pass
def _u7enc(s):
    """str -> IMAP modified UTF-7 (RFC 3501 5.1.3), the form folder and label names take on the wire."""
    import base64
    out, buf = [], ''
    def flush():
        nonlocal buf
        if buf: out.append('&' + base64.b64encode(buf.encode('utf-16-be')).decode().rstrip('=').replace('/', ',') + '-'); buf = ''
    for ch in s:
        if 0x20 <= ord(ch) <= 0x7e: flush(); out.append('&-' if ch == '&' else ch)
        else: buf += ch
    flush(); return ''.join(out)
def _u7dec(s):
    import base64
    def one(m):
        b = m.group(1)
        if not b: return '&'
        b = b.replace(',', '/'); b += '=' * (-len(b) % 4)
        try: return base64.b64decode(b).decode('utf-16-be')
        except Exception: return m.group(0)
    return re.sub(r'&([A-Za-z0-9+,]*)-', one, s)
def _is_gmail(m):
    try: t, d = m.capability(); return t == 'OK' and b'X-GM-EXT-1' in (d[0] or b'').upper()
    except Exception: return False
def _gm_labels(m, uid):
    """The message's Gmail labels (decoded), or None when the uid is not in the selected folder."""
    t, d = m.uid('fetch', str(uid).encode(), '(X-GM-LABELS)')
    meta = b' '.join(x[0] if isinstance(x, tuple) else x for x in (d or []) if x)
    mm = re.search(rb'X-GM-LABELS \((.*?)\)(?: UID| \)|\)|$)', meta)
    if not mm: return None
    toks = re.findall(rb'"((?:[^"\\]|\\.)*)"|([^\s"()]+)', mm.group(1))
    return [_u7dec((q or a).decode(errors='replace').replace('\\"', '"').replace('\\\\', '\\')) for q, a in toks]
def mail_labels(box, folder, uid, add=(), remove=(), archive=False):
    """Gmail only: add/remove labels by name (each must exist), and/or archive (remove from Inbox, labels stay).
    -> {'labels': [...] , 'archived': bool} or None when the message is not in the folder."""
    m = _imap(box)
    try:
        if not _is_gmail(m): raise MailLabelError('labels work only on a Gmail mailbox; this mailbox has folders instead (see `folders`)')
        names = [_u7dec(f['name']) for f in _folders(m) if '\\Noselect' not in f['flags'] and not f['name'].startswith('[Gmail]') and f['name'].upper() != 'INBOX']
        def known(n):
            n = str(n or '').strip()
            hit = n if n in names else next((x for x in names if x.lower() == n.lower()), None)
            if not hit: raise MailLabelError(f'no label “{n}” in this mailbox. Labels: ' + ', '.join(sorted(names))[:1500])
            return hit
        add, remove = [known(x) for x in add if str(x).strip()], [known(x) for x in remove if str(x).strip()]
        if not (add or remove or archive): raise MailLabelError('nothing to do: give a label to add or remove, or archive')
        _sel(m, folder, ro=False)
        if _gm_labels(m, uid) is None: return None
        q = lambda xs: '(' + ' '.join('"' + _u7enc(x).replace('\\', '\\\\').replace('"', '\\"') + '"' for x in xs) + ')'
        if add and m.uid('store', str(uid).encode(), '+X-GM-LABELS', q(add))[0] != 'OK': raise MailLabelError('Gmail refused adding the label')
        if remove and m.uid('store', str(uid).encode(), '-X-GM-LABELS', q(remove))[0] != 'OK': raise MailLabelError('Gmail refused removing the label')
        labels = _gm_labels(m, uid) or []
        if archive:
            if m.uid('store', str(uid).encode(), '-X-GM-LABELS', '(\\Inbox)')[0] != 'OK': raise MailLabelError('Gmail refused archiving the message')
            labels = [x for x in labels if x != '\\Inbox']
        return {'uid': uid, 'folder': folder, 'labels': labels, 'archived': bool(archive), 'added': add, 'removed': remove}
    finally:
        try: m.logout()
        except Exception: pass
MAIL_ADDR = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")
MAIL_MAX_RCPT, MAIL_RATE_N, MAIL_RATE_WIN = 20, 30, 3600000
def mail_addrs(v):
    """'a@x, B <b@y>' or list -> [(name, addr)]; raises ValueError on a bad address."""
    if not v: return []
    items = v if isinstance(v, list) else [v]; out = []
    if any('\n' in str(x) or '\r' in str(x) for x in items): raise ValueError('an address cannot contain a line break')  # header injection
    for nm, ad in _eu.getaddresses([str(x)[:2000] for x in items]):
        if not nm and not ad: continue
        if not MAIL_ADDR.match(ad or '') or len(ad) > 254: raise ValueError(f'invalid address: {(ad or nm)[:80]}')
        out.append((nm[:100], ad))
    return out
def mail_build(box, user, o, orig=None):
    from email.message import EmailMessage
    to, cc, bcc = mail_addrs(o.get('to')), mail_addrs(o.get('cc')), mail_addrs(o.get('bcc'))
    if not to: raise ValueError('need at least one To address')
    if len(to) + len(cc) + len(bcc) > MAIL_MAX_RCPT: raise ValueError(f'too many recipients (max {MAIL_MAX_RCPT})')
    subj = _s(o.get('subject'), 300).replace('\n', ' ').replace('\r', ' '); body = str(o.get('body') or '')[:100000]
    if not subj and not body.strip(): raise ValueError('need subject or body')
    e = EmailMessage(); e['From'] = _eu.formataddr((box.get('name') or '', user))
    e['To'] = ', '.join(_eu.formataddr(x) for x in to)
    if cc: e['Cc'] = ', '.join(_eu.formataddr(x) for x in cc)
    e['Subject'] = subj; e['Date'] = _eu.formatdate(localtime=True); e['Message-ID'] = _eu.make_msgid(domain=user.split('@')[-1])
    if orig and orig.get('message_id'):
        e['In-Reply-To'] = orig['message_id']; e['References'] = ((orig.get('references') or '') + ' ' + orig['message_id']).strip()[:2000]
    e.set_content(body)
    if o.get('html'): e.add_alternative(mail_clean_html(str(o['html'])[:200000]), subtype='html')
    mail_attach(e, o)
    return e, [a for _, a in to + cc + bcc]
MAIL_ATT_N, MAIL_ATT_MAX = 5, 8 * 1024 * 1024  # files per email; bytes for all of them together (an approval keeps them in its Mongo row)
def mail_attachments(o):
    """o['attachments'] = [{name, data: base64, mime?}] -> [(name, bytes, maintype, subtype)]. ValueError when invalid or too big."""
    import base64 as _b64, mimetypes as _mt
    items = o.get('attachments') or []
    if not isinstance(items, list) or len(items) > MAIL_ATT_N: raise ValueError(f'at most {MAIL_ATT_N} attachments')
    out, total = [], 0
    for a in items:
        if not isinstance(a, dict) or not isinstance(a.get('data'), str): raise ValueError('each attachment needs a name and base64 data')
        name = re.sub(r'[\x00-\x1f/\\]+', '', str(a.get('name') or 'file'))[:120].strip() or 'file'
        try: raw = _b64.b64decode(a['data'], validate=True)
        except ValueError: raise ValueError(f'attachment {name}: data is not base64') from None
        total += len(raw)
        if not raw or total > MAIL_ATT_MAX: raise ValueError(f'attachments must be non-empty and {MAIL_ATT_MAX // 1048576} MB at most in total')
        mime = str(a.get('mime') or '') if re.fullmatch(r'[a-z]+/[\w.+-]+', str(a.get('mime') or '')) else (_mt.guess_type(name)[0] or 'application/octet-stream')
        out.append((name, raw, *mime.split('/', 1)))
    return out
def mail_attach(e, o):
    for name, raw, main, sub in mail_attachments(o): e.add_attachment(raw, maintype=main, subtype=sub, filename=name)
def _orig_ids(m, folder, uid):
    _sel(m, folder); t, d = m.uid('fetch', str(uid).encode(), '(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID REFERENCES)])')
    raw = next((x[1] for x in d if isinstance(x, tuple)), None)
    if raw is None: raise ValueError('reply-to message not found')
    h = _em.message_from_bytes(raw); return {'message_id': (h.get('message-id') or '').strip(), 'references': ' '.join((h.get('references') or '').split())}
def _sent(m):
    fs = _folders(m)
    for f in fs:
        if '\\Sent' in f['flags']: return f['name']
    return next((f['name'] for f in fs if f['name'].split('.')[-1].lower() == 'sent'), 'INBOX.Sent')
def mail_send(box, o, smtp_factory=None):
    """Sends over SMTP SSL 465, then copies to Sent and drops the source draft. smtp_factory is for tests (mocked SMTP)."""
    import smtplib
    u, pw = mail_creds(box); orig = None; m = None
    if o.get('reply_to_uid'):
        m = _imap(box); orig = _orig_ids(m, _s(o.get('reply_folder') or 'INBOX', 120), int(o['reply_to_uid']))
    e, rcpt = mail_build(box, u, o, orig)
    if smtp_factory: sm = smtp_factory(); sm.login(u, pw)
    else: sm = TACC.smtp_open(box, u, pw)  # SSL or STARTTLS, password or XOAUTH2; logged in
    try: sm.send_message(e, from_addr=u, to_addrs=rcpt)
    finally:
        try: sm.quit()
        except Exception: pass
    res = {'ok': True, 'message_id': e['Message-ID'], 'to': rcpt, 'subject': e['Subject'], 'saved_to_sent': False, 'draft_deleted': False}
    try:
        m = m or _imap(box); sf = _sent(m)
        res['saved_to_sent'] = m.append(_q(sf), '(\\Seen)', imaplib.Time2Internaldate(time.time()), e.as_bytes())[0] == 'OK'
        if o.get('draft_uid'):
            df = _drafts(m); _sel(m, df, ro=False); m.uid('store', str(int(o['draft_uid'])).encode(), '+FLAGS', '(\\Deleted)'); m.expunge(); res['draft_deleted'] = True
    except Exception as x: print('mail after-send:', type(x).__name__, flush=True)
    finally:
        try: m and m.logout()
        except Exception: pass
    return res
# v107: sender name settings + message check
MAIL_SPAM = ['free', 'winner', 'win', 'urgent', 'boss', 'cash', 'prize', 'guarantee', 'guaranteed', 'act now', 'limited time', 'click here', 'congratulations', 'risk-free', 'no cost', 'cheap', '100%', 'earn money', 'make money', 'bonus', 'offer expires', 'buy now', 'order now', 'deal', 'discount', 'lottery', 'credit', 'viagra', 'crypto', 'bitcoin', 'casino', 'loan', 'miễn phí', 'khuyến mãi', 'trúng thưởng', 'gấp']
def _spamw(t):
    t = ' ' + re.sub(r'\s+', ' ', t.lower()) + ' '
    return sorted({w for w in MAIL_SPAM if (w in t if not w.isalpha() else re.search(r'(?<![\w])' + re.escape(w) + r'(?![\w])', t))} | ({'$'} if '$' in t else set()))
def mail_name_check(n):
    n = str(n or '').strip(); why = []
    if not n: return ['empty']
    if len(n) > 40: why.append('longer than 40 characters')
    if re.search(r'[\w.+-]+@[\w-]+\.\w+|https?://|www\.|\b[\w-]+\.(com|net|org|io|vn|site|co)\b', n, re.I): why.append('contains an email address or URL')
    if re.search(r"[^\w\s.'&-]|[\d_]", n): why.append('contains symbols, digits or emoji (only letters, spaces and . \' & - are allowed)')
    if re.search(r"[.'&-]{2,}|!!|\?\?", n): why.append('has repeated punctuation')
    t = re.sub(r'(?<=[^\W\d_])\.(?=\s|$)', '', n).replace(' & ', ' ')
    if re.search(r"(^|[^\w])[.'&-]|[.'&-](?![^\W\d_])", t): why.append("punctuation (. ' & -) must sit between words, e.g. O'Neil, Mary-Jane, J. Smith, Tom & Co")
    letters = [c for c in n if c.isalpha()]
    if len(letters) >= 4 and all(c.isupper() for c in letters): why.append('is ALL CAPS')
    sw = _spamw(n)
    if sw: why.append('contains spammy words: ' + ', '.join(sw))
    return why
async def mail_settings(T, bid, box):
    d = await MSET.find_one({'tenant_id': T, 'staff': bid}, {'_id': 0}) or {}
    mode = d.get('send_mode') if d.get('send_mode') in MAIL_MODES else 'on' if box.get('agent_send_enabled') else 'off'  # how the agent may send
    return {'from_name': d.get('from_name') or box.get('name') or next((x['name'] for x in BOTS if x['id'] == bid), bid), 'signature': d.get('signature') or '', 'send_mode': mode,
            'saved': bool(d), 'updated': d.get('updated'), 'updated_by': d.get('updated_by')}
MAIL_MODES = ('off', 'approve', 'on')  # drafts only / an owner or admin approves each email in the chat / sends freely
async def mail_prepare(T, bid, box, o):
    """-> (box with the sender name, message with the signature, None) or (None, None, (code, error body)). No SMTP."""
    cur = await mail_settings(T, bid, box); why = mail_name_check(cur['from_name'])
    if why: return None, None, (409, {'error': 'sender name needs changing', 'reasons': why, 'from_name': cur['from_name'], 'suggestion': await mail_suggest(T, bid, box)})  # v107: before any SMTP
    box, o = {**box, 'name': cur['from_name']}, dict(o)
    if cur['signature'].strip() and cur['signature'].strip() not in str(o.get('body') or ''): o['body'] = str(o.get('body') or '').rstrip() + '\n\n' + cur['signature'].strip()
    try: mail_build(box, box.get('address') or 'x@x.x', o)  # validate before touching SMTP
    except ValueError as e: return None, None, (400, {'error': str(e)})
    if not await mail_rate_ok(T, bid): return None, None, (429, {'error': f'send limit reached ({MAIL_RATE_N} per hour for this mailbox)'})
    return box, o, None
async def mail_send_now(T, bid, box, o, by):
    """-> (code, body): one email sent over SMTP and logged (no bodies in the log)."""
    box, o, err = await mail_prepare(T, bid, box, o)
    if err: return err
    try: r = await asyncio.to_thread(mail_send, box, o)
    except ValueError as e: return 400, {'error': str(e)}
    except Exception as e:
        print('mail send:', type(e).__name__, flush=True)
        await MS.insert_one({'tenant_id': T, 'staff': bid, 'by': by, 'to': mail_addrs(o.get('to')) and [a for _, a in mail_addrs(o.get('to')) + mail_addrs(o.get('cc')) + mail_addrs(o.get('bcc'))], 'subject': _s(o.get('subject'), 300), 'at': now_ms(), 'ok': False, 'error': type(e).__name__})
        return 502, {'error': 'mail server refused the message' if 'SMTP' in type(e).__name__ else 'send failed'}
    await MS.insert_one({'tenant_id': T, 'staff': bid, 'by': by, 'to': r['to'], 'subject': r['subject'], 'message_id': r['message_id'], 'at': now_ms(), 'ok': True, 'reply_to_uid': o.get('reply_to_uid'), 'draft_uid': o.get('draft_uid')})
    return 201, r
async def mail_ask(T, bid, box, o, chat):
    """'Ask me each time': checks the email, then posts it in the chat the request came from with Approve / Reject buttons."""
    if not (chat or {}).get('wid'): return 409, {'error': 'This email needs an owner or admin to approve it in a chat, and this conversation has none. Save it as a draft instead.'}
    pbox, po, err = await mail_prepare(T, bid, box, o)
    if err: return err
    aid = 'ma_' + secrets.token_hex(8)
    await db.mail_approvals.insert_one({'id': aid, 'tenant_id': T, 'staff': bid, 'o': o, 'chat': chat, 'status': 'pending', 'created': now_ms(),
                                        'expire_at': datetime.fromtimestamp(time.time() + 7 * 86400, timezone.utc)})
    rc = lambda k: ', '.join(a for _, a in mail_addrs(po.get(k)))
    text = (f"📧 {pbox['name']} wants to send an email\nFrom: {pbox['name']} <{pbox.get('address')}>\nTo: {rc('to')}" + (f"\nCc: {rc('cc')}" if po.get('cc') else '')
            + (f"\nBcc: {rc('bcc')}" if po.get('bcc') else '') + f"\nSubject: {_s(po.get('subject'), 300)}\n\n{str(po.get('body') or '')[:2500]}"
            + ('\n\n📎 ' + ', '.join(f'{n} ({len(r) / 1024:.0f} KB)' for n, r, _, _ in mail_attachments(po)) if po.get('attachments') else ''))
    try: ok = await SWR.ask_approval(sys.modules[__name__], chat['wid'], chat['chat_id'], text, aid)
    except Exception as e: print('mail ask:', type(e).__name__, e, flush=True); ok = False
    if not ok:
        await db.mail_approvals.delete_one({'id': aid})
        return 502, {'error': 'Could not post the approval request in the chat. Save it as a draft instead.'}
    return 202, {'pending': True, 'approval_id': aid, 'message': 'Waiting for an owner or admin to tap Approve in this chat.'}
async def mail_approval_tap(T, staff, aid, ok, who):
    """An owner or admin tapped Approve / Reject on a pending email (staff_wiring checks who). -> the line added to that message."""
    d = await db.mail_approvals.find_one_and_update({'id': aid, 'tenant_id': T, 'staff': staff, 'status': 'pending'}, {'$set': {'status': 'sending' if ok else 'rejected', 'by': who, 'at': now_ms()}})
    if not d: return 'This request was already handled or has expired.'
    if not ok: return f'✖️ Rejected by {who}. Not sent.'
    box = {**mail_cfg().get(T, {}), **await TACC.mail_boxes(sys.modules[__name__], T)}.get(staff)
    try: code, r = (await mail_send_now(T, staff, await TACC.ready(sys.modules[__name__], box), d['o'], 'telegram:' + who)) if box else (404, {'error': 'the mailbox was disconnected'})
    except TACC.ToolError as e: code, r = 502, {'error': 'mailbox sign-in: ' + str(e)}
    await db.mail_approvals.update_one({'id': aid}, {'$set': {'status': 'sent' if code == 201 else 'failed', 'result': r.get('error') or r.get('message_id')}})
    return f"✅ Approved by {who} and sent to {', '.join(r.get('to') or [])}." if code == 201 else f"⚠️ Approved by {who}, but not sent: {r.get('error')}"
async def mail_suggest(T, bid, box):
    staff = box.get('name') or next((x['name'] for x in BOTS if x['id'] == bid), bid); first = re.split(r'[\s·•|,-]+', staff.strip())[0] or 'Team'
    co = box.get('company') or (await TEN.find_one({'id': T}) or {}).get('name') or T
    co = re.sub(r"[^\w\s.'&-]|[\d_]", '', co).strip() or 'our team'
    return f'{first} from {co}'[:40]
def _words(t): return re.findall(r"[^\W\d_][\w'’-]*", t)
def mail_rules(subject, body, name_why):
    s, b = str(subject or '').strip(), str(body or '').strip(); out = []
    def add(ok, label, tip=''): out.append({'ok': ok, 'check': label, **({'tip': tip} if tip and not ok else {})})
    add(not name_why, 'Sender name', '; '.join(name_why))
    add(bool(s), 'Subject present', 'Add a subject.')
    if s:
        add(3 <= len(s) <= 78 and len(_words(s)) >= 2, 'Subject length', 'Use 2–10 words (3–78 characters).')
        L = [c for c in s if c.isalpha()]; add(not (len(L) >= 4 and all(c.isupper() for c in L)), 'Subject not ALL CAPS', 'Use normal capitalisation.')
        add(not re.search(r'[!?]{2,}|\${2,}|!.*!', s), 'No !!! or $$$ in subject', 'Drop the extra punctuation.')
        w = _spamw(s); add(not w, 'No spam trigger words in subject', 'Avoid: ' + ', '.join(w))
    n = len(_words(b)); add(n >= 20, 'Body length', f'Only {n} words; write at least 2–3 full sentences (20+ words).')
    first = b.splitlines()[0].lower() if b else ''
    add(bool(re.match(r"\s*(hi|hello|hey|dear|good (morning|afternoon|evening)|greetings|xin chào|chào|kính gửi)\b", first)), 'Greeting', 'Start with a greeting, e.g. "Hi Sam,".')
    tail = '\n'.join(b.splitlines()[-4:]).lower()
    add(bool(re.search(r'(regards|thanks|thank you|best|cheers|sincerely|trân trọng|cảm ơn)', tail)), 'Sign-off / signature', 'End with a sign-off and your name (or set a signature in ⚙︎ Settings).')
    links = re.findall(r'https?://\S+|www\.\S+', b)
    add(not (links and len(_words(re.sub(r'https?://\S+|www\.\S+', '', b))) < 8), 'Not link-only', 'Add some text around the link.')
    add(len(links) <= 3, 'Few links', f'{len(links)} links; keep it to 3 or fewer.')
    add(not re.search(r'\b(bit\.ly|tinyurl\.com|goo\.gl|t\.co|ow\.ly|is\.gd|buff\.ly|cutt\.ly|rb\.gy|shorturl\.at)/', b, re.I), 'No URL shorteners', 'Use the full link instead of a shortener.')
    L = [c for c in b if c.isalpha()]; add(not (len(L) >= 10 and sum(c.isupper() for c in L) > .6 * len(L)), 'Body not ALL CAPS', 'Use normal capitalisation.')
    w = _spamw(b); add(not w, 'No spam trigger words in body', 'Avoid: ' + ', '.join(w))
    return out
def _ai_key():
    for p in ('/secrets/anthropic-key.txt',):
        try:
            k = open(p).read().strip()
            if k: return k
        except Exception: pass
    return None
MAIL_AI_MODEL = os.environ.get('MAIL_AI_MODEL', 'claude-opus-5-5')
def mail_ai_review(frm, subject, body, rules):
    k = _ai_key()
    if not k: return None
    prompt = ('You review a business email before it is sent, to keep it out of spam folders and make it read well. Reply with JSON only: '
              '{"verdict": "Looks good" | "Could land in spam" | "Likely spam", "fixes": [up to 3 short concrete fixes], "rewrite": {"subject": "...", "body": "..."} or null}. '
              'Give a rewrite only when it clearly helps; keep the sender\'s meaning, language and facts, do not invent details, keep it short and natural.\n\n'
              f'From name: {frm}\nSubject: {subject}\nBody:\n{body[:6000]}\n\nRule checks that failed: ' + json.dumps([r for r in rules if not r['ok']], ensure_ascii=False))
    req = urllib.request.Request('https://api.anthropic.com/v1/messages', method='POST', data=json.dumps({'model': MAIL_AI_MODEL, 'max_tokens': 1200, 'messages': [{'role': 'user', 'content': prompt}]}).encode(),
                                 headers={'x-api-key': k, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: t = ''.join(c.get('text', '') for c in json.load(r).get('content', []))
        o = json.loads(t[t.find('{'): t.rfind('}') + 1])
        v = o.get('verdict') if o.get('verdict') in ('Looks good', 'Could land in spam', 'Likely spam') else 'Could land in spam'
        rw = o.get('rewrite') if isinstance(o.get('rewrite'), dict) and (o['rewrite'].get('subject') or o['rewrite'].get('body')) else None
        return {'verdict': v, 'fixes': [str(x)[:300] for x in (o.get('fixes') or [])][:3], 'rewrite': {'subject': str(rw.get('subject') or subject)[:300], 'body': str(rw.get('body') or body)[:20000]} if rw else None}
    except Exception as e: print('mail ai:', type(e).__name__, flush=True); return {'error': 'AI review unavailable right now'}
async def mail_rate_ok(T, bid):
    return await MS.count_documents({'tenant_id': T, 'staff': bid, 'at': {'$gt': now_ms() - MAIL_RATE_WIN}}) < MAIL_RATE_N
def mail_pub(bid, b): return {'staff': bid, 'name': b.get('name') or next((x['name'] for x in BOTS if x['id'] == bid), bid), 'address': b.get('address'), 'agent_send_enabled': bool(b.get('agent_send_enabled'))}
# ---- v110: per-staff Channels (MOCK: sample data only, no WhatsApp connection). See docs/channels.md ----
CH_PROVIDERS = [{'id': 'whatsapp', 'name': 'WhatsApp', 'enabled': True}, {'id': 'telegram', 'name': 'Telegram', 'enabled': True}, {'id': 'zalo', 'name': 'Zalo', 'enabled': True}, {'id': 'facebook', 'name': 'Facebook', 'enabled': True}]  # v124: YouTube removed from staff Channels (Insights YouTube untouched)
CH_WARN = 'Uses WhatsApp Web login. Against WhatsApp terms — use a spare number, never your main one.'
CH_CONN: dict = {}  # (T, staff) -> {'status', 'phone', 'connected_at', 'qr_at'}; mock state, in memory
CH_GROUPS = [
    {'id': 'g1', 'kind': 'group', 'name': 'Indie Makers — Discussion', 'members': 812, 'ago': 7},
    {'id': 'g2', 'kind': 'group', 'name': 'Product Feedback Circle', 'members': 236, 'ago': 42},
    {'id': 'g3', 'kind': 'group', 'name': 'Small Business Owners', 'members': 1540, 'ago': 95},
    {'id': 'g4', 'kind': 'group', 'name': 'New Users Help', 'members': 389, 'ago': 300},
    {'id': 'c1', 'kind': 'channel', 'name': 'Daily Tips', 'members': 5320, 'ago': 60},
    {'id': 'c2', 'kind': 'channel', 'name': 'Product Updates', 'members': 12800, 'ago': 1440}]
CH_MSGS = [('Minh Anh', 'Does the app export to CSV yet? I need it for my monthly report.'),
    ('Tuan Nguyen', 'Check Settings → Export, it shipped last week.'),
    ('Linh Tran', 'Agreed, but it only exports the current month for now.'),
    ('Sarah K.', 'Does anyone have a good guide for setting up the team workspace?'),
    ('Hoang Long', 'Live Q&A tonight at 8pm, send your questions here.'),
    ('David Le', 'Thanks all — very helpful thread 🙏')]

def ch_conn(T, sid):
    k = (T, sid)
    if k not in CH_CONN and any(b['id'] == sid and str(b.get('name', '')).lower().startswith('alex') for b in tbots(T)):
        CH_CONN[k] = {'status': 'connected', 'phone': '+84 9xx xxx 123', 'label': 'spare', 'connected_at': now_ms() - 86400000 * 3}
    return CH_CONN.get(k) or {'status': 'disconnected'}

def ch_pub(T, sid):
    c = ch_conn(T, sid); o = {'id': 'whatsapp', 'provider': 'whatsapp', 'status': c['status']}
    if c['status'] == 'connected': o.update(phone=c['phone'], label=c.get('label'), connected_at=c.get('connected_at'))
    return o

def ch_qr():  # fake QR: a deterministic grid SVG, clearly not a real WhatsApp code
    import random; r = random.Random(now_ms() // 20000); n = 25
    cells = ''.join(f'<rect x="{x}" y="{y}" width="1" height="1"/>' for y in range(n) for x in range(n) if r.random() < .45 or (x < 7 and y < 7) or (x > 17 and y < 7) or (x < 7 and y > 17))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 29 29" shape-rendering="crispEdges"><rect x="-2" y="-2" width="29" height="29" fill="#fff"/><g fill="#000">{cells}</g><text x="12.5" y="13.5" font-size="3" text-anchor="middle" fill="#c00" font-family="sans-serif">SAMPLE</text></svg>'

async def ch_api_mock(req, p, method, T, actor):
    """v110 mock (dev only: PV_CH_MOCK=1). actor like mail_api: ('owner', email, role) | ('master', None) | ('bot', bot_id)."""
    if actor[0] == 'owner' and actor[2] not in ('owner', 'admin'): return J(403, {'error': 'workspace owner/admin only'})
    staff = [b for b in tbots(T) if actor[0] != 'bot' or b['id'] == actor[1]]
    parts = [x for x in p.split('/')[3:] if x]
    if not parts:
        if method != 'GET': return J(405, {'error': 'GET only'})
        return J(200, {'sample': True, 'providers': CH_PROVIDERS, 'warning': CH_WARN, 'staff': [{'staff': b['id'], 'name': b.get('name'), 'channels': [ch_pub(T, b['id'])]} for b in staff]})
    sid = parts[0]
    if not any(b['id'] == sid for b in staff): return J(404, {'error': 'no such staff'})
    if len(parts) == 1: return J(200, {'sample': True, 'staff': sid, 'channels': [ch_pub(T, sid)]})
    if parts[1] != 'whatsapp': return J(404, {'error': 'provider not available yet (coming soon)'})
    k, c, rest = (T, sid), ch_conn(T, sid), parts[2:]
    if not rest:
        if method == 'GET': return J(200, {'sample': True, **ch_pub(T, sid)})
        if method == 'DELETE': CH_CONN[k] = {'status': 'disconnected'}; return J(200, {'sample': True, 'status': 'disconnected'})
        return J(405, {'error': 'GET or DELETE'})
    if rest == ['connect'] and method == 'POST':
        o = await jbody(req) or {}
        if not (isinstance(o, dict) and o.get('ack') is True): return J(400, {'error': 'confirm the warning first: {"ack": true}', 'warning': CH_WARN})
        if c['status'] == 'connected': return J(409, {'error': 'already connected; disconnect first'})
        CH_CONN[k] = {'status': 'qr', 'qr_at': now_ms()}
        return J(200, {'sample': True, 'status': 'qr', 'qr': {'format': 'svg', 'data': ch_qr(), 'expires_in': 20}, 'warning': CH_WARN})
    if rest == ['status'] and method == 'GET':
        o = {'sample': True, **ch_pub(T, sid)}
        if c['status'] == 'qr': o['qr'] = {'format': 'svg', 'data': ch_qr(), 'expires_in': 20}
        return J(200, o)
    if rest == ['mock-scan'] and method == 'POST':  # mock only: stands in for the phone scanning the QR
        if c['status'] != 'qr': return J(409, {'error': 'start connect first'})
        CH_CONN[k] = {'status': 'connected', 'phone': '+84 9xx xxx ' + str(abs(hash(sid)) % 900 + 100), 'label': 'spare', 'connected_at': now_ms()}
        return J(200, {'sample': True, **ch_pub(T, sid)})
    if c['status'] != 'connected': return J(409, {'error': 'WhatsApp not connected for this staff'})
    if rest == ['groups'] and method == 'GET':
        fol = {x['group']: x.get('follow') async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'whatsapp'}, {'_id': 0})}
        return J(200, {'sample': True, 'groups': [{'id': g['id'], 'kind': g['kind'], 'name': g['name'], 'members': g['members'], 'last_at': now_ms() - g['ago'] * 60000, 'following': bool(fol.get(g['id']))} for g in CH_GROUPS]})
    g = next((x for x in CH_GROUPS if len(rest) >= 2 and rest[0] == 'groups' and x['id'] == rest[1]), None)
    if not g: return J(404, {'error': 'not found'})
    if rest[2:] == ['follow'] and method in ('PUT', 'POST'):
        o = await jbody(req) or {}; f = bool(o.get('follow')) if isinstance(o, dict) else False
        await CHF.update_one({'tenant_id': T, 'staff': sid, 'provider': 'whatsapp', 'group': g['id']}, {'$set': {'follow': f, 'updated_at': now_ms()}}, upsert=True)
        return J(200, {'sample': True, 'group': g['id'], 'following': f})
    if rest[2:] == ['messages'] and method == 'GET':
        t0 = now_ms() - g['ago'] * 60000
        return J(200, {'sample': True, 'read_only': True, 'group': {'id': g['id'], 'name': g['name'], 'kind': g['kind']},
                       'messages': [{'id': f"{g['id']}-{i}", 'sender': n, 'ts': t0 - (len(CH_MSGS) - 1 - i) * 540000, 'text': t} for i, (n, t) in enumerate(CH_MSGS)]})
    return J(405, {'error': 'method not allowed'})

# ---- v111: real Channels via the palverse-wa service (Baileys, read-only). docs/channels.md ----
try: WACFG = json.load(open(f'{SEC}/wa.json', encoding='utf-8'))  # {"url": "http://palverse-wa:8793", "token": "..."}
except Exception: WACFG = None
CH_MOCK = os.environ.get('PV_CH_MOCK') == '1'
async def wax(method, path, body=None, timeout=40):
    if not WACFG: return 503, {'error': 'the WhatsApp service is not configured'}, None
    return await asyncio.to_thread(_sbx, method, path, body, False, WACFG, 'WhatsApp service', timeout)
def ch_key(T, sid): return re.sub(r'[^A-Za-z0-9_-]', '-', f'{T}__{sid}')[:120]
def ch_mask(ph):
    d = re.sub(r'\D', '', str(ph or ''))
    return f'+{d[:2]} {"•" * 3} {"•" * 3} {d[-3:]}' if len(d) >= 6 else None
def ch_health(st):
    return {'connected': 'connected', 'qr': 'waiting for scan', 'pairing': 'waiting for pairing code entry', 'starting': 'starting', 'reconnecting': 'reconnecting', 'needs_rescan': 'needs re-scan',
            'logged_out': 'logged out — scan again', 'banned': 'banned or blocked by WhatsApp', 'disconnected': 'not connected'}.get(st, st)
def ch_out(sid, w):
    w = w or {}; st = w.get('status') or 'disconnected'
    o = {'id': 'whatsapp', 'provider': 'whatsapp', 'status': st, 'health': ch_health(st), 'phone': ch_mask(w.get('phone')), 'last_sync': w.get('last_sync'), 'error': w.get('error')}
    if w.get('qr') and st == 'qr': o['qr'] = {'format': 'svg', 'data': w['qr'], 'expires_in': 20}
    if w.get('pairing_code') and st == 'pairing': c = str(w['pairing_code']); o['pairing_code'] = c[:4] + '-' + c[4:] if len(c) == 8 else c
    return o
async def ch_retention(T):
    x = await CHS.find_one({'tenant_id': T}) or {}; return int(x.get('retention_days') or 30)
async def ch_ingest(req):
    a = req.headers.get('authorization', '')
    if WACFG and eq(a, 'Bearer ' + WACFG['token']): prov, CRX = 'whatsapp', r'[\w.-]+@(g\.us|newsletter)'
    elif TGCFG and eq(a, 'Bearer ' + TGCFG['token']): prov, CRX = 'telegram', r'tg:-?\d{1,20}'  # v116: palverse-tg
    elif ZLCFG and eq(a, 'Bearer ' + ZLCFG['token']): prov, CRX = 'zalo', r'zl:\d{1,25}'  # v123: palverse-zalo
    elif FBSVC and eq(a, 'Bearer ' + FBSVC['token']): prov, CRX = 'facebook', r'fb:[A-Za-z0-9._-]{1,100}'  # palverse-fb
    else: return J(401, {'error': 'invalid token'})
    o = await jbody(req, 4000000) or {}; items = o.get('items') if isinstance(o, dict) else None
    if not isinstance(items, list): return J(400, {'error': 'need {items: [...]}'})
    TS = {b['id']: BOT_T[b['id']] for b in BOTS}; ret = {}; n = 0
    for it in items[:1000]:
        if not isinstance(it, dict): continue
        T, sid, chat, mid = str(it.get('tenant') or ''), str(it.get('staff') or ''), str(it.get('chat') or ''), str(it.get('id') or '')
        if TS.get(sid) != T or not mid or not re.fullmatch(CRX, chat): continue
        if not await CHF.find_one({'tenant_id': T, 'staff': sid, 'provider': prov, 'group': chat, 'follow': True}): continue  # followed chats only
        if T not in ret: ret[T] = await ch_retention(T)
        ts = num(it.get('ts')) or now_ms()
        doc = {'tenant_id': T, 'staff': sid, 'provider': prov, 'chat': chat, 'chat_name': _s(it.get('chat_name') or '', 200),
               'kind': ('channel' if it.get('kind') == 'channel' else 'group') if prov == 'telegram' else 'group' if prov in ('zalo', 'facebook') else 'channel' if chat.endswith('@newsletter') else 'group',
               'id': mid[:100], 'sender': _s(it.get('sender') or '', 120), 'ts': ts, 'from_me': it.get('from_me') is True,
               'sender_h': hashlib.sha256(f'{T}:{ {"whatsapp": "wa", "telegram": "tg", "facebook": "fb"}.get(prov, "zl")}:{it["sender_id"]}'.encode()).hexdigest()[:12] if it.get('sender_id') else None,  # v114: hash only, never the number
               'text': str(it.get('text') or '')[:8000], 'media': _s(it.get('media') or '', 20) or None,
               'expire_at': datetime.fromtimestamp(ts / 1000 + ret[T] * 86400, timezone.utc)}
        await CHM.update_one({'tenant_id': T, 'staff': sid, 'chat': chat, 'id': doc['id']}, {'$setOnInsert': doc}, upsert=True); n += 1
    return J(200, {'stored': n})

# ---- v116: Telegram personal-account reader via palverse-tg (Telethon MTProto user session, no browser, read-only). docs/channels.md ----
try: TGCFG = json.load(open(f'{SEC}/tg.json', encoding='utf-8'))  # {"url": "http://palverse-tg:8794", "token": "..."}
except Exception: TGCFG = None
TG_WARN = "Logs in as this staff's personal Telegram account (like Telegram Web) and reads only the groups and channels you follow. Read-only: Palverse never sends. Telegram may limit accounts that look automated — use a spare, established account."
def tg_keys():  # read fresh each time so a new file works without a restart; never logged or returned
    try:
        e = dict(re.findall(r'^\s*(TG_API_ID|TG_API_HASH)\s*=\s*"?([^"\s]+)"?', open(f'{SEC}/telegram-api.env', encoding='utf-8').read(), re.M))
        i, h = e.get('TG_API_ID', ''), e.get('TG_API_HASH', '').lower()
        return {'api_id': int(i), 'api_hash': h} if i.isdigit() and re.fullmatch(r'[0-9a-f]{32}', h) else None
    except Exception: return None
async def tgx(method, path, body=None, timeout=40):
    if not TGCFG: return 503, {'error': 'the Telegram service is not configured'}, None
    c, w, h = await asyncio.to_thread(_sbx, method, path, body, False, TGCFG, 'Telegram service', timeout)
    if isinstance(w, dict) and w.get('keys') is False and (k := tg_keys()):
        await asyncio.to_thread(_sbx, 'POST', '/keys', k, False, TGCFG, 'Telegram service', 10)
        c, w, h = await asyncio.to_thread(_sbx, method, path, body, False, TGCFG, 'Telegram service', timeout)
    return c, w, h
async def tg_watch():  # hand the API keys to palverse-tg after either side restarts, so saved logins resume
    while True:
        try:
            if TGCFG and (k := tg_keys()):
                c, w, _ = await asyncio.to_thread(_sbx, 'GET', '/health', None, False, TGCFG, 'Telegram service', 5)
                if c == 200 and not w.get('keys'): await asyncio.to_thread(_sbx, 'POST', '/keys', k, False, TGCFG, 'Telegram service', 10)
        except Exception: pass
        await asyncio.sleep(60)
def tg_health(st):
    return {'connected': 'connected', 'qr': 'waiting for QR scan', 'code': 'waiting for login code', 'password': 'waiting for 2FA password', 'starting': 'starting',
            'expired': 'QR expired', 'error': 'login failed', 'logged_out': 'logged out — connect again', 'nokeys': 'Telegram API keys not set', 'disconnected': 'not connected'}.get(st, st)
def tg_out(w, keys=True):
    w = w or {}; st = w.get('status') or 'disconnected'
    if st == 'disconnected' and not keys: st = 'nokeys'
    o = {'id': 'telegram', 'provider': 'telegram', 'status': st, 'health': tg_health(st), 'phone': w.get('phone'), 'last_sync': w.get('last_sync'), 'error': w.get('error')}
    if w.get('qr') and st == 'qr': o['qr'] = {'format': 'svg', 'data': w['qr'], 'expires_in': 30}
    return o
async def tg_status(K):
    keys = bool(tg_keys()); c, w, _ = await tgx('GET', f'/sessions/{K}/status', timeout=10)
    return tg_out(w if c == 200 else {'status': 'disconnected', 'error': (w or {}).get('error') if keys else None}, keys)
async def tg_api(req, rest, method, T, sid, K, admin):
    """v116. Telegram routes under /api/channels/<staff>/telegram. Owner/admin only. Read-only: no send route exists."""
    if not admin: return J(403, {'error': 'owner/admin only'})
    if rest in ([], ['status']) and method == 'GET': return J(200, await tg_status(K))
    if rest == [] and method == 'DELETE':  # logs out on Telegram and deletes the saved login
        c, w, _ = await tgx('DELETE', f'/sessions/{K}', timeout=30)
        if c != 200: return J(c, w)
        await CHF.delete_many({'tenant_id': T, 'staff': sid, 'provider': 'telegram'}); return J(200, {'status': 'disconnected'})
    if rest in (['connect', 'qr'], ['connect', 'phone']) and method == 'POST':
        o = await jbody(req) or {}
        if not (isinstance(o, dict) and o.get('ack') is True): return J(400, {'error': 'confirm the warning first: {"ack": true}', 'warning': TG_WARN})
        if not tg_keys(): return J(503, {'error': 'Telegram API keys not set', 'status': 'nokeys'})
        cur = await tg_status(K)
        if cur['status'] == 'connected': return J(409, {'error': 'already connected; disconnect first'})
        b = {'tenant': T, 'staff': sid}
        if rest[1] == 'phone':
            ph = re.sub(r'[\s()+.-]', '', str(o.get('phone') or ''))
            if not re.fullmatch(r'[1-9]\d{7,14}', ph): return J(400, {'error': 'enter the phone number with country code, e.g. +84 912 345 678'})
            b['phone'] = ph
        c, w, _ = await tgx('POST', f'/sessions/{K}/{rest[1]}', b, timeout=60)
        return J(200, tg_out(w)) if c == 200 else J(c, w)
    if rest in (['code'], ['password']) and method == 'POST':
        o = await jbody(req) or {}; v = str((o or {}).get(rest[0]) or '') if isinstance(o, dict) else ''
        c, w, _ = await tgx('POST', f'/sessions/{K}/{rest[0]}', {rest[0]: v}, timeout=40); v = o = None  # 2FA password: passed through once, never stored or logged
        return J(200, tg_out(w)) if c == 200 else J(c, w)
    if rest == ['cancel'] and method == 'POST':
        c, w, _ = await tgx('POST', f'/sessions/{K}/cancel', timeout=20); return J(c, w)
    if rest == ['chats'] and method == 'GET':
        c, w, _ = await tgx('GET', f'/sessions/{K}/chats' + ('?refresh=1' if req.query_params.get('refresh') == '1' else ''), timeout=60)
        if c != 200: return J(c, w)
        fol = {x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'telegram', 'follow': True}, {'_id': 0, 'group': 1})}
        G = sorted(({'id': x['id'], 'kind': x.get('kind'), 'name': x.get('name') or 'Chat', 'members': x.get('members'), 'last_at': x.get('last_at'), 'following': x['id'] in fol}
                    for x in w.get('chats') or [] if x.get('kind') in ('group', 'channel')), key=lambda g: (not g['following'], -(g['last_at'] or 0)))
        return J(200, {'last_sync': w.get('last_sync'), 'groups': G})
    if len(rest) == 3 and rest[0] == 'chats':
        gid = rest[1]
        if not re.fullmatch(r'tg:-?\d{1,20}', gid): return J(404, {'error': 'not found'})
        if rest[2] == 'follow' and method in ('PUT', 'POST'):
            o = await jbody(req) or {}; f = bool(o.get('follow')) if isinstance(o, dict) else False
            await CHF.update_one({'tenant_id': T, 'staff': sid, 'provider': 'telegram', 'group': gid}, {'$set': {'follow': f, 'updated_at': now_ms()}}, upsert=True)
            ids = [x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'telegram', 'follow': True}, {'_id': 0, 'group': 1})]
            c, w, _ = await tgx('PUT', f'/sessions/{K}/follow', {'ids': ids}, timeout=10)
            return J(200, {'group': gid, 'following': f, 'synced': c == 200})
        if rest[2] == 'messages' and method == 'GET':
            q = req.query_params; lim = min(max(int(q.get('limit') or 100) if str(q.get('limit') or '').isdigit() else 100, 1), 500)
            M = [{'id': x['id'], 'sender': x.get('sender') or '', 'ts': x['ts'], 'text': x.get('text') or '', 'media': x.get('media')}
                 async for x in CHM.find({'tenant_id': T, 'staff': sid, 'chat': gid}, {'_id': 0}).sort('ts', -1).limit(lim)]
            d = await CHM.find_one({'tenant_id': T, 'staff': sid, 'chat': gid, 'chat_name': {'$nin': ['', None]}}, {'chat_name': 1, 'kind': 1}, sort=[('ts', -1)]) or {}
            return J(200, {'read_only': True, 'group': {'id': gid, 'name': d.get('chat_name') or 'Telegram chat', 'kind': d.get('kind') or 'group'}, 'messages': M[::-1]})
    return J(405, {'error': 'method not allowed'})

# ---- v123: Zalo personal-account reader via palverse-zalo (zca-js 2.2.0, unofficial, imitates Zalo Web; no browser; read-only, groups only). docs/channels.md ----
try: ZLCFG = json.load(open(f'{SEC}/zalo.json', encoding='utf-8'))  # {"url": "http://palverse-zalo:8795", "token": "..."}
except Exception: ZLCFG = None
ZL_WARN = "Logs in as this staff's personal Zalo account (like Zalo Web, by QR scan) and reads only the groups you follow. Read-only: Palverse never sends. This uses an unofficial method; Zalo may lock or ban accounts that look automated - use a spare, established account, never your main business account. Opening Zalo Web/PC on the same account disconnects Palverse."
async def zlx(method, path, body=None, timeout=40):
    if not ZLCFG: return 503, {'error': 'the Zalo service is not configured'}, None
    return await asyncio.to_thread(_sbx, method, path, body, False, ZLCFG, 'Zalo service', timeout)
def zl_health(st):
    return {'connected': 'connected', 'qr': 'waiting for QR scan', 'scanned': 'scanned - confirm on the phone', 'starting': 'starting', 'expired': 'QR expired', 'error': 'login failed',
            'logged_out': 'logged out - connect again', 'needs_reconnect': 'needs reconnect (Zalo opened elsewhere)', 'disconnected': 'not connected'}.get(st, st)
def zl_out(w):
    w = w or {}; st = w.get('status') or 'disconnected'
    o = {'id': 'zalo', 'provider': 'zalo', 'status': st, 'health': zl_health(st), 'last_sync': w.get('last_sync'), 'error': w.get('error')}
    if w.get('qr') and st == 'qr': o['qr'] = {'format': 'png', 'data': w['qr'], 'expires_in': 100}
    return o
async def zl_status(K):
    c, w, _ = await zlx('GET', f'/sessions/{K}/status', timeout=10); return zl_out(w if c == 200 else {'status': 'disconnected', 'error': (w or {}).get('error')})
async def zl_api(req, rest, method, T, sid, K, admin):
    """v123. Zalo routes under /api/channels/<staff>/zalo. Owner/admin only. Read-only: no send route exists."""
    if not admin: return J(403, {'error': 'owner/admin only'})
    if rest in ([], ['status']) and method == 'GET': return J(200, await zl_status(K))
    if rest == [] and method == 'DELETE':
        c, w, _ = await zlx('DELETE', f'/sessions/{K}', timeout=30)
        if c != 200: return J(c, w)
        await CHF.update_many({'tenant_id': T, 'staff': sid, 'provider': 'zalo'}, {'$set': {'follow': False, 'updated_at': now_ms()}}); return J(200, {'status': 'disconnected'})
    if rest == ['connect', 'qr'] and method == 'POST':
        o = await jbody(req) or {}
        if not (isinstance(o, dict) and o.get('ack') is True): return J(400, {'error': 'confirm the warning first: {"ack": true}', 'warning': ZL_WARN})
        if (await zl_status(K))['status'] == 'connected': return J(409, {'error': 'already connected; disconnect first'})
        c, w, _ = await zlx('POST', f'/sessions/{K}/qr', {'tenant': T, 'staff': sid}, timeout=40)
        if c == 200:  # re-send follows so a re-login keeps them
            ids = [x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'zalo', 'follow': True}, {'_id': 0, 'group': 1})]
            if ids: await zlx('PUT', f'/sessions/{K}/follow', {'ids': ids}, timeout=10)
        return J(200, zl_out(w)) if c == 200 else J(c, w)
    if rest == ['cancel'] and method == 'POST':
        c, w, _ = await zlx('POST', f'/sessions/{K}/cancel', timeout=20); return J(c, w)
    if rest == ['chats'] and method == 'GET':
        c, w, _ = await zlx('GET', f'/sessions/{K}/chats' + ('?refresh=1' if req.query_params.get('refresh') == '1' else ''), timeout=90)
        if c != 200: return J(c, w)
        fol = {x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'zalo', 'follow': True}, {'_id': 0, 'group': 1})}
        G = sorted(({'id': x['id'], 'kind': 'group', 'name': x.get('name') or 'Group', 'members': x.get('members'), 'last_at': x.get('last_at'), 'following': x['id'] in fol}
                    for x in w.get('chats') or []), key=lambda g: (not g['following'], -(g['last_at'] or 0), g['name']))
        return J(200, {'last_sync': w.get('last_sync'), 'groups': G})
    if len(rest) == 3 and rest[0] == 'chats':
        gid = rest[1]
        if not re.fullmatch(r'zl:\d{1,25}', gid): return J(404, {'error': 'not found'})
        if rest[2] == 'follow' and method in ('PUT', 'POST'):
            o = await jbody(req) or {}; f = bool(o.get('follow')) if isinstance(o, dict) else False
            nm = _s(o.get('name'), 200) if isinstance(o, dict) else ''
            await CHF.update_one({'tenant_id': T, 'staff': sid, 'provider': 'zalo', 'group': gid}, {'$set': {'follow': f, 'updated_at': now_ms(), **({'name': nm} if nm else {})}}, upsert=True)
            ids = [x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'zalo', 'follow': True}, {'_id': 0, 'group': 1})]
            c, w, _ = await zlx('PUT', f'/sessions/{K}/follow', {'ids': ids}, timeout=10)
            return J(200, {'group': gid, 'following': f, 'synced': c == 200})
        if rest[2] == 'messages' and method == 'GET':
            M = [{'id': x['id'], 'sender': x.get('sender') or '', 'ts': x['ts'], 'text': x.get('text') or '', 'media': x.get('media')}
                 async for x in CHM.find({'tenant_id': T, 'staff': sid, 'provider': 'zalo', 'chat': gid}, {'_id': 0}).sort('ts', -1).limit(200)]
            d = await CHM.find_one({'tenant_id': T, 'staff': sid, 'chat': gid, 'chat_name': {'$nin': ['', None]}}, {'chat_name': 1}, sort=[('ts', -1)]) or {}
            f = await CHF.find_one({'tenant_id': T, 'staff': sid, 'provider': 'zalo', 'group': gid}) or {}
            return J(200, {'read_only': True, 'group': {'id': gid, 'name': d.get('chat_name') or f.get('name') or 'Zalo group', 'kind': 'group'}, 'messages': M[::-1]})
    return J(405, {'error': 'method not allowed'})

# ---- Facebook groups via palverse-fb (headless Chromium logged in with cookies the owner pastes; read-only, groups only). docs/channels.md ----
try: FBSVC = json.load(open(f'{SEC}/facebook.json', encoding='utf-8'))  # {"url": "http://palverse-fb:8796", "token": "..."}  # v194: was FBCFG, which overwrote the Firebase login config (broke Google sign-in and exposed this token in /api/auth/config)
except Exception: FBSVC = None
FB_WARN = ("Reads Facebook groups as this staff's personal Facebook account, using session cookies you paste (never a password). Read-only: Palverse never posts, "
           "comments or reacts. Facebook forbids automated access: it may ask for a security check or disable the account - use a spare account only.")
async def fbx(method, path, body=None, timeout=40):
    if not FBSVC: return 503, {'error': 'the Facebook service is not configured'}, None
    return await asyncio.to_thread(_sbx, method, path, body, False, FBSVC, 'Facebook service', timeout)
def fb_out(w):
    w = w or {}; st = w.get('status') or 'disconnected'
    h = {'connected': 'connected', 'checking': 'checking the login', 'needs_reconnect': 'Facebook asked to log in again', 'error': 'could not read Facebook', 'disconnected': 'not connected'}.get(st, st)
    return {'id': 'facebook', 'provider': 'facebook', 'status': st, 'health': h, 'last_sync': w.get('last_sync'), 'last_run': w.get('last_run'), 'error': w.get('error')}
async def fb_status(K):
    c, w, _ = await fbx('GET', f'/sessions/{K}/status', timeout=10); return fb_out(w if c == 200 else {'status': 'disconnected', 'error': (w or {}).get('error')})
async def fb_api(req, rest, method, T, sid, K, admin):
    """Facebook routes under /api/channels/<staff>/facebook. Owner/admin only. Read-only: no posting route exists."""
    if not admin: return J(403, {'error': 'owner/admin only'})
    if rest in ([], ['status']) and method == 'GET': return J(200, await fb_status(K))
    if rest == [] and method == 'DELETE':
        c, w, _ = await fbx('DELETE', f'/sessions/{K}', timeout=30)
        if c != 200: return J(c, w)
        await CHF.update_many({'tenant_id': T, 'staff': sid, 'provider': 'facebook'}, {'$set': {'follow': False, 'updated_at': now_ms()}}); return J(200, {'status': 'disconnected'})
    if rest == ['connect'] and method == 'POST':
        o = await jbody(req) or {}; o = o if isinstance(o, dict) else {}
        if o.get('ack') is not True: return J(400, {'error': 'confirm the warning first: {"ack": true}', 'warning': FB_WARN})
        c, w, _ = await fbx('POST', f'/sessions/{K}/connect', {'tenant': T, 'staff': sid, 'c_user': _s(o.get('c_user'), 30), 'xs': _s(o.get('xs'), 400), 'datr': _s(o.get('datr'), 80)}, timeout=150)
        if c == 200 and w.get('status') == 'connected':  # re-send follows so a re-login keeps them
            ids = [x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'facebook', 'follow': True}, {'_id': 0, 'group': 1})]
            if ids: await fbx('PUT', f'/sessions/{K}/follow', {'ids': ids}, timeout=10)
        return J(200, fb_out(w)) if c == 200 else J(c, w)
    if rest == ['chats'] and method == 'GET':
        c, w, _ = await fbx('GET', f'/sessions/{K}/chats' + ('?refresh=1' if req.query_params.get('refresh') == '1' else ''), timeout=150)
        if c != 200: return J(c, w)
        fol = {x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'facebook', 'follow': True}, {'_id': 0, 'group': 1})}
        G = sorted(({'id': x['id'], 'kind': 'group', 'name': x.get('name') or 'Group', 'members': None, 'last_at': x.get('last_at'), 'following': x['id'] in fol}
                    for x in w.get('chats') or []), key=lambda g: (not g['following'], -(g['last_at'] or 0), g['name']))
        return J(200, {'last_sync': w.get('last_sync'), 'groups': G})
    if len(rest) == 3 and rest[0] == 'chats':
        gid = rest[1]
        if not re.fullmatch(r'fb:[A-Za-z0-9._-]{1,100}', gid): return J(404, {'error': 'not found'})
        if rest[2] == 'follow' and method in ('PUT', 'POST'):
            o = await jbody(req) or {}; f = bool(o.get('follow')) if isinstance(o, dict) else False
            nm = _s(o.get('name'), 200) if isinstance(o, dict) else ''
            if f and await CHF.count_documents({'tenant_id': T, 'staff': sid, 'provider': 'facebook', 'follow': True, 'group': {'$ne': gid}}) >= 10: return J(409, {'error': 'max 10 followed Facebook groups'})
            await CHF.update_one({'tenant_id': T, 'staff': sid, 'provider': 'facebook', 'group': gid}, {'$set': {'follow': f, 'updated_at': now_ms(), **({'name': nm} if nm else {})}}, upsert=True)
            ids = [x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'facebook', 'follow': True}, {'_id': 0, 'group': 1})]
            c, w, _ = await fbx('PUT', f'/sessions/{K}/follow', {'ids': ids}, timeout=10)
            return J(200, {'group': gid, 'following': f, 'synced': c == 200})
        if rest[2] == 'messages' and method == 'GET':
            M = [{'id': x['id'], 'sender': x.get('sender') or '', 'ts': x['ts'], 'text': x.get('text') or '', 'media': x.get('media')}
                 async for x in CHM.find({'tenant_id': T, 'staff': sid, 'provider': 'facebook', 'chat': gid}, {'_id': 0}).sort('ts', -1).limit(200)]
            f = await CHF.find_one({'tenant_id': T, 'staff': sid, 'provider': 'facebook', 'group': gid}) or {}
            d = await CHM.find_one({'tenant_id': T, 'staff': sid, 'chat': gid, 'chat_name': {'$nin': ['', None]}}, {'chat_name': 1}, sort=[('ts', -1)]) or {}
            return J(200, {'read_only': True, 'group': {'id': gid, 'name': d.get('chat_name') or f.get('name') or 'Facebook group', 'kind': 'group'}, 'messages': M[::-1]})
    return J(405, {'error': 'method not allowed'})

# ---- v126: Telegram BOT sender (Bot API getMe/sendMessage from palverse-web). Tokens only in /tgbots.json (= $PV_SECRETS/tgbots.json, 0600), never returned or logged. ----
TB_FILE = '/tgbots.json'; TB_RE = re.compile(r'\d{5,15}:[A-Za-z0-9_-]{30,64}'); TB_CHAT = re.compile(r'-?\d{1,20}|@[A-Za-z][A-Za-z0-9_]{3,31}')
TB_RL = {'g': [], 'c': {}, 'm': {}}; TB_LOCK = asyncio.Lock()
def tb_load():
    try:
        with open(TB_FILE, encoding='utf-8') as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception: return {}
def tb_save(d):  # in place: the file is a bind mount, so no rename
    fd = os.open(TB_FILE, os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(fd, 'r+', encoding='utf-8') as f: f.seek(0); f.truncate(); json.dump(d, f); f.flush(); os.fsync(f.fileno())
    try: os.chmod(TB_FILE, 0o600)
    except Exception: pass
def tb_mask(bid): return f'{bid}:••••••••'
def tb_call(tok, meth, body=None):
    """Returns (ok, result_or_error_dict). Never puts the token in an error or log."""
    import urllib.error
    q = urllib.request.Request(f'https://api.telegram.org/bot{tok}/{meth}', data=json.dumps(body or {}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(q, timeout=15) as r: j = json.load(r)
    except urllib.error.HTTPError as e:
        try: j = json.load(e)
        except Exception: j = {'ok': False, 'error_code': e.code, 'description': ''}
    except Exception: return False, {'code': 0, 'error': 'Could not reach Telegram. Try again in a minute.'}
    if j.get('ok'): return True, j.get('result')
    c, d = j.get('error_code') or 0, str(j.get('description') or '')[:200]; ra = (j.get('parameters') or {}).get('retry_after')
    m = ('That bot token is not valid. Copy it again from @BotFather.' if c in (401, 404) and meth == 'getMe' else
         'The bot token stopped working (revoked?). Remove the bot and add the new token.' if c in (401, 404) else
         'The user blocked the bot or never pressed /start. Ask them to open the bot and press Start.' if c == 403 and 'blocked' in d.lower() else
         'The bot is not a member of that group or channel. Add the bot first.' if c == 403 else
         'Chat not found. Check the chat ID, and make sure the user pressed /start or the bot was added to the group.' if c == 400 and 'chat not found' in d.lower() else
         f'Telegram is rate-limiting this bot. Wait {ra or "a few"} seconds.' if c == 429 else
         'Telegram rejected the message: ' + d.replace(tok, '•') if c == 400 else f'Telegram error {c}.')
    return False, {'code': c, 'error': m, 'retry_after': ra}
def tb_rate(chat):
    """~1/s per chat, 20/min per group (negative id), 30/s global. Returns seconds to wait or 0."""
    t = time.time(); g = [x for x in TB_RL['g'] if t - x < 1]; TB_RL['g'] = g
    if len(g) >= 30: return 1
    if t - TB_RL['c'].get(chat, 0) < 1: return 1
    if str(chat).startswith('-'):
        m = [x for x in TB_RL['m'].get(chat, []) if t - x < 60]; TB_RL['m'][chat] = m
        if len(m) >= 20: return int(61 - (t - m[0]))
    hold = TB_RL.get('hold', {}).get(chat, 0)
    if hold > t: return int(hold - t) + 1
    return 0
def tb_mark(chat):
    t = time.time(); TB_RL['g'].append(t); TB_RL['c'][chat] = t
    if str(chat).startswith('-'): TB_RL['m'].setdefault(chat, []).append(t)
async def tb_discover(T, sid, bid, b):
    """v126: read-only discovery. getUpdates (my_chat_member, message, channel_post) -> ch_bot_chats. Never replies. Skips if a webhook is set."""
    ok, r = await asyncio.to_thread(tb_call, b['token'], 'getWebhookInfo')
    if not ok: return {'error': r['error']}
    if r.get('url'): return {'webhook': True, 'error': 'This bot has a webhook set by another app, so Palverse cannot read its updates without breaking that app. Save chat IDs by hand instead.'}
    m = await TBK.find_one({'tenant_id': T, 'staff': sid, 'bot': bid, 'chat_id': '_offset'}) or {}; off = m.get('offset') or 0; n = 0
    for _ in range(5):
        ok, U = await asyncio.to_thread(tb_call, b['token'], 'getUpdates', {'offset': off, 'limit': 100, 'timeout': 0, 'allowed_updates': ['my_chat_member', 'message', 'channel_post']})
        if not ok: return {'error': U['error']}
        if not U: break
        for u in U:
            off = max(off, u['update_id'] + 1); mc = u.get('my_chat_member'); msg = u.get('message') or u.get('channel_post')
            ch = (mc or msg or {}).get('chat') or {}
            if not ch or ch.get('type') == 'private' and not msg: continue
            st = (mc.get('new_chat_member') or {}).get('status') if mc else None
            title = ch.get('title') or ' '.join(x for x in (ch.get('first_name'), ch.get('last_name')) if x) or (('@' + ch['username']) if ch.get('username') else str(ch.get('id')))
            await TBK.update_one({'tenant_id': T, 'staff': sid, 'bot': bid, 'chat_id': str(ch['id'])}, {'$set': {'title': _s(title, 200), 'type': ch.get('type'), 'seen_at': now_ms(), **({'status': st} if st else {})}, '$setOnInsert': {'status': 'member'}} if not st else {'$set': {'title': _s(title, 200), 'type': ch.get('type'), 'seen_at': now_ms(), 'status': st}}, upsert=True); n += 1
        await TBK.update_one({'tenant_id': T, 'staff': sid, 'bot': bid, 'chat_id': '_offset'}, {'$set': {'offset': off}}, upsert=True)
        if len(U) < 100: break
    return {'updates': n}
async def tb_targets(T, sid, bids):
    """Named targets: chats each bot has seen + groups/channels from the staff's personal Telegram (palverse-tg; ids are already Bot API ids) + saved chats."""
    out = {}
    async for x in TBK.find({'tenant_id': T, 'staff': sid, 'bot': {'$in': list(bids)}, 'chat_id': {'$ne': '_offset'}}, {'_id': 0}):
        o = out.setdefault(x['chat_id'], {'id': x['chat_id'], 'title': x.get('title'), 'type': x.get('type'), 'bots': {}, 'sources': []})
        o['bots'][x['bot']] = x.get('status') or 'member'; o['sources'].append('bot') if 'bot' not in o['sources'] else None
    c, w, _ = await tgx('GET', f'/sessions/{ch_key(T, sid)}/chats', timeout=20)
    for x in (w.get('chats') or []) if c == 200 else []:
        if x.get('kind') not in ('group', 'channel') or not str(x.get('id', '')).startswith('tg:'): continue
        cid = x['id'][3:]; o = out.setdefault(cid, {'id': cid, 'title': x.get('name'), 'type': 'channel' if x.get('kind') == 'channel' else 'group', 'bots': {}, 'sources': []})
        o['title'] = o.get('title') or x.get('name'); o['sources'].append('personal')
    async for x in TBC.find({'tenant_id': T, 'staff': sid}, {'_id': 0}):
        o = out.setdefault(x['chat_id'], {'id': x['chat_id'], 'title': None, 'type': None, 'bots': {}, 'sources': []}); o['label'] = x.get('label'); o['sources'].append('saved')
    return sorted(out.values(), key=lambda o: (not o['bots'], (o.get('label') or o.get('title') or o['id']).lower()))

async def tb_api(req, rest, method, T, sid, actor):
    """v126. /api/channels/<staff>/tgbots/... Owner/admin only (actor 'owner' with role owner/admin, or master)."""
    if actor[0] == 'bot': return J(403, {'error': 'owner/admin only'})
    who = actor[1] if actor[0] == 'owner' else 'master'; key = f'{T}/{sid}'
    def bots(): return (tb_load().get(key) or {})
    def pub(): return [{'id': i, 'username': b.get('username'), 'name': b.get('name'), 'token': tb_mask(i), 'added_at': b.get('added_at')} for i, b in bots().items()]
    if rest == [] and method == 'GET':
        C = [{'id': x['chat_id'], 'label': x.get('label') or x['chat_id']} async for x in TBC.find({'tenant_id': T, 'staff': sid}, {'_id': 0}).sort('label', 1)]
        L = [{k: x.get(k) for k in ('at', 'by', 'bot', 'chat', 'label', 'title', 'type', 'ok', 'error', 'message_id', 'length')} async for x in TBL.find({'tenant_id': T, 'staff': sid}, {'_id': 0}).sort('at', -1).limit(30)]
        return J(200, {'bots': pub(), 'chats': C, 'log': L, 'targets': await tb_targets(T, sid, bots().keys())})
    if rest == ['bots'] and method == 'POST':
        o = await jbody(req) or {}; tok = str(o.get('token') or '').strip() if isinstance(o, dict) else ''
        if not TB_RE.fullmatch(tok): return J(400, {'error': 'That does not look like a bot token (it looks like 123456789:AA...). Copy it from @BotFather.'})
        if len(bots()) >= 5: return J(409, {'error': 'up to 5 bots per staff member'})
        ok, r = await asyncio.to_thread(tb_call, tok, 'getMe')
        if not ok: return J(400, {'error': r['error']})
        if not r.get('is_bot'): return J(400, {'error': 'That token is not for a bot.'})
        bid = str(r['id'])
        async with TB_LOCK:
            d = tb_load(); d.setdefault(key, {})[bid] = {'token': tok, 'username': r.get('username'), 'name': r.get('first_name'), 'added_at': now_ms(), 'added_by': who}; tb_save(d)
        return J(200, {'bot': {'id': bid, 'username': r.get('username'), 'name': r.get('first_name'), 'token': tb_mask(bid)}})
    if len(rest) == 3 and rest[0] == 'bots' and rest[2] == 'refresh' and method == 'POST':
        b = bots().get(rest[1])
        if not b: return J(404, {'error': 'no such bot'})
        r = await tb_discover(T, sid, rest[1], b); return J(200, {**r, 'targets': await tb_targets(T, sid, bots().keys())})
    if len(rest) == 2 and rest[0] == 'bots' and method == 'DELETE':
        async with TB_LOCK:
            d = tb_load(); (d.get(key) or {}).pop(rest[1], None); tb_save(d)
        return J(200, {'removed': rest[1]})
    if rest == ['chats'] and method == 'POST':
        o = await jbody(req) or {}; cid = _s(o.get('chat_id'), 40) if isinstance(o, dict) else ''; lb = _s(o.get('label'), 80) if isinstance(o, dict) else ''
        if not TB_CHAT.fullmatch(cid): return J(400, {'error': 'Chat ID must be a number like 123456789 or -1001234567890, or @channelname.'})
        if await TBC.count_documents({'tenant_id': T, 'staff': sid}) >= 200: return J(409, {'error': 'up to 200 saved chats'})
        await TBC.update_one({'tenant_id': T, 'staff': sid, 'chat_id': cid}, {'$set': {'label': lb or cid, 'updated_at': now_ms(), 'by': who}}, upsert=True)
        return J(200, {'id': cid, 'label': lb or cid})
    if len(rest) == 2 and rest[0] == 'chats' and method == 'DELETE':
        await TBC.delete_one({'tenant_id': T, 'staff': sid, 'chat_id': rest[1]}); return J(200, {'removed': rest[1]})
    if rest == ['send'] and method == 'POST':
        o = await jbody(req, 16384) or {}
        if not isinstance(o, dict) or o.get('confirm') is not True: return J(400, {'error': 'confirm the send first: {"confirm": true}'})
        bid = str(o.get('bot') or ''); cid = _s(o.get('chat_id'), 40); txt = str(o.get('text') or '').strip()
        b = bots().get(bid)
        if not b: return J(404, {'error': 'no such bot'})
        tg = next((x for x in await tb_targets(T, sid, [bid]) if x['id'] == cid), None)
        if not tg: return J(400, {'error': 'Unknown chat. Pick one from the list (press Refresh) or save its chat ID first.'})
        c = {'label': tg.get('label') or tg.get('title') or cid}
        if not 1 <= len(txt) <= 4096: return J(400, {'error': 'Message must be 1-4096 characters.'})
        w = tb_rate(cid)
        if w: return J(429, {'error': f'Slow down: wait {w} s before sending to this chat again.', 'retry_after': w})
        tb_mark(cid)
        ok, r = await asyncio.to_thread(tb_call, b['token'], 'sendMessage', {'chat_id': cid, 'text': txt, 'disable_web_page_preview': True})
        if not ok and r.get('code') == 429 and r.get('retry_after'): TB_RL.setdefault('hold', {})[cid] = time.time() + int(r['retry_after'])
        ent = {'tenant_id': T, 'staff': sid, 'at': now_ms(), 'by': who, 'bot': '@' + str(b.get('username') or bid), 'chat': cid, 'label': c.get('label'), 'title': tg.get('title'), 'type': tg.get('type'), 'ok': ok,
               'error': None if ok else r['error'], 'message_id': r.get('message_id') if ok else None, 'length': len(txt), 'text_sha256': hashlib.sha256(txt.encode()).hexdigest()}
        await TBL.insert_one(ent)
        if not ok: return J(429 if r.get('code') == 429 else 400, {'error': r['error'], 'retry_after': r.get('retry_after')})
        return J(200, {'sent': True, 'message_id': r.get('message_id'), 'chat': cid, 'title': tg.get('title'), 'type': tg.get('type')})
    return J(405, {'error': 'method not allowed'})

async def ch_api(req, p, method, T, actor):
    """v111. actor: ('owner', email, role) | ('master', None) | ('bot', bot_id). Read-only: there is no send route."""
    if CH_MOCK: return await ch_api_mock(req, p, method, T, actor)
    if actor[0] == 'owner' and actor[2] not in ('owner', 'admin'): return J(403, {'error': 'workspace owner/admin only'})
    admin = actor[0] != 'bot'
    staff = [b for b in tbots(T) if admin or b['id'] == actor[1]]
    parts = [urllib.parse.unquote(x) for x in p.split('/')[3:] if x]
    if parts == ['settings']:
        if method == 'GET': return J(200, {'retention_days': await ch_retention(T)})
        if not admin: return J(403, {'error': 'owner/admin only'})
        o = await jbody(req) or {}; d = int(o.get('retention_days') or 0) if isinstance(o, dict) and str(o.get('retention_days', '')).isdigit() else 0
        if not 1 <= d <= 365: return J(400, {'error': 'retention_days must be 1-365'})
        await CHS.update_one({'tenant_id': T}, {'$set': {'retention_days': d}}, upsert=True); return J(200, {'retention_days': d})
    if not parts:
        if method != 'GET': return J(405, {'error': 'GET only'})
        c, w, _ = await wax('GET', f'/sessions?tenant={urllib.parse.quote(T)}', timeout=10)
        W = {x.get('staff'): x for x in (w.get('sessions') or [])} if c == 200 else {}
        tk = bool(tg_keys()); c2, w2, _ = await tgx('GET', f'/sessions?tenant={urllib.parse.quote(T)}', timeout=10)
        TW = {x.get('staff'): x for x in (w2.get('sessions') or [])} if c2 == 200 else {}
        c3, w3, _ = await zlx('GET', f'/sessions?tenant={urllib.parse.quote(T)}', timeout=10)
        ZW = {x.get('staff'): x for x in (w3.get('sessions') or [])} if c3 == 200 else {}
        c4, w4, _ = await fbx('GET', f'/sessions?tenant={urllib.parse.quote(T)}', timeout=10)
        FW = {x.get('staff'): x for x in (w4.get('sessions') or [])} if c4 == 200 else {}
        return J(200, {'sample': False, 'service': 'ok' if c == 200 else (w or {}).get('error', 'unreachable'), 'providers': [x for x in CH_PROVIDERS], 'warning': CH_WARN,
                       'retention_days': await ch_retention(T), 'tg_service': 'ok' if c2 == 200 else (w2 or {}).get('error', 'unreachable'), 'tg_keys': tk, 'tg_warning': TG_WARN, 'zl_service': 'ok' if c3 == 200 else (w3 or {}).get('error', 'unreachable'), 'zl_warning': ZL_WARN, 'fb_service': 'ok' if c4 == 200 else (w4 or {}).get('error', 'unreachable'), 'fb_warning': FB_WARN,
                       'staff': [{'staff': b['id'], 'name': b.get('name'), 'channels': [ch_out(b['id'], W.get(b['id'])), tg_out(TW.get(b['id']), tk), zl_out(ZW.get(b['id'])), fb_out(FW.get(b['id']))]} for b in staff]})
    sid = parts[0]
    if not any(b['id'] == sid for b in staff): return J(404, {'error': 'no such staff'})
    K = ch_key(T, sid)
    async def st():
        c, w, _ = await wax('GET', f'/sessions/{K}/status', timeout=10); return ch_out(sid, w if c == 200 else {'status': 'disconnected', 'error': (w or {}).get('error')})
    if len(parts) == 1: return J(200, {'staff': sid, 'channels': [await st(), await tg_status(K), await zl_status(K), await fb_status(K)]})
    if parts[1] == 'telegram': return await tg_api(req, parts[2:], method, T, sid, K, admin)
    if parts[1] == 'tgbots': return await tb_api(req, parts[2:], method, T, sid, actor)
    if parts[1] == 'zalo': return await zl_api(req, parts[2:], method, T, sid, K, admin)
    if parts[1] == 'facebook': return await fb_api(req, parts[2:], method, T, sid, K, admin)
    if parts[1] != 'whatsapp': return J(404, {'error': 'provider not available yet (coming soon)'})
    rest = parts[2:]
    if rest in ([], ['status'], ['connect'], ['pair'], ['cancel']) and method != 'GET' and not admin: return J(403, {'error': 'owner/admin only'})
    if not rest:
        if method == 'GET': return J(200, await st())
        if method == 'DELETE':
            c, w, _ = await wax('DELETE', f'/sessions/{K}', timeout=30)
            if c != 200: return J(c, w)
            await CHF.delete_many({'tenant_id': T, 'staff': sid, 'provider': 'whatsapp'}); return J(200, {'status': 'disconnected'})
        return J(405, {'error': 'GET or DELETE'})
    if rest == ['status'] and method == 'GET': return J(200, await st())
    if rest == ['connect'] and method == 'POST':
        o = await jbody(req) or {}
        if not (isinstance(o, dict) and o.get('ack') is True): return J(400, {'error': 'confirm the warning first: {"ack": true}', 'warning': CH_WARN})
        cur = await st()
        if cur['status'] == 'connected': return J(409, {'error': 'already connected; disconnect first'})
        c, w, _ = await wax('POST', f'/sessions/{K}/connect', {'tenant': T, 'staff': sid}, timeout=40)
        return J(200 if c == 200 else c, ch_out(sid, w) if c == 200 else w)
    if rest == ['pair'] and method == 'POST':  # v112: link with phone number (pairing code) instead of QR
        o = await jbody(req) or {}
        if not (isinstance(o, dict) and o.get('ack') is True): return J(400, {'error': 'confirm the warning first: {"ack": true}', 'warning': CH_WARN})
        ph = re.sub(r'[\s()+.-]', '', str(o.get('phone') or ''))
        if not re.fullmatch(r'[1-9]\d{7,14}', ph): return J(400, {'error': 'enter the spare phone number with country code, e.g. +84 912 345 678'})
        cur = await st()
        if cur['status'] == 'connected': return J(409, {'error': 'already connected; disconnect first'})
        c, w, _ = await wax('POST', f'/sessions/{K}/pair', {'tenant': T, 'staff': sid, 'phone': ph}, timeout=60)
        return J(200 if c == 200 else c, ch_out(sid, w) if c == 200 else w)
    if rest == ['cancel'] and method == 'POST':
        c, w, _ = await wax('POST', f'/sessions/{K}/cancel', timeout=20); return J(c, w)
    if rest == ['groups'] and method == 'GET':
        if not admin: return J(403, {'error': 'owner/admin only for now'})
        c, w, _ = await wax('GET', f'/sessions/{K}/chats' + ('?refresh=1' if req.query_params.get('refresh') == '1' else ''), timeout=40)
        if c != 200: return J(c, w)
        fol = {x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'whatsapp', 'follow': True}, {'_id': 0, 'group': 1})}
        G = sorted(({'id': x['jid'], 'kind': x.get('kind'), 'name': x.get('name') or x['jid'].split('@')[0], 'members': x.get('members'), 'last_at': x.get('last_at'), 'following': x['jid'] in fol}
                    for x in w.get('chats') or [] if x.get('kind') in ('group', 'channel')), key=lambda g: (not g['following'], -(g['last_at'] or 0)))
        return J(200, {'last_sync': w.get('last_sync'), 'groups': G})
    if len(rest) == 3 and rest[0] == 'groups':
        gid = rest[1]
        if not re.fullmatch(r'[\w.-]+@(g\.us|newsletter)', gid): return J(404, {'error': 'not found'})
        if rest[2] == 'follow' and method in ('PUT', 'POST'):
            if not admin: return J(403, {'error': 'owner/admin only'})
            o = await jbody(req) or {}; f = bool(o.get('follow')) if isinstance(o, dict) else False
            await CHF.update_one({'tenant_id': T, 'staff': sid, 'provider': 'whatsapp', 'group': gid}, {'$set': {'follow': f, 'updated_at': now_ms()}}, upsert=True)
            jids = [x['group'] async for x in CHF.find({'tenant_id': T, 'staff': sid, 'provider': 'whatsapp', 'follow': True}, {'_id': 0, 'group': 1})]
            c, w, _ = await wax('PUT', f'/sessions/{K}/follow', {'jids': jids}, timeout=10)
            return J(200, {'group': gid, 'following': f, 'synced': c == 200})
        if rest[2] == 'messages' and method == 'GET':
            if not admin: return J(403, {'error': 'reading messages is owner/admin only for now'})
            q = req.query_params; lim = min(max(int(q.get('limit') or 100) if str(q.get('limit') or '').isdigit() else 100, 1), 500)
            M = [{'id': x['id'], 'sender': x.get('sender') or '', 'ts': x['ts'], 'text': x.get('text') or '', 'media': x.get('media')}
                 async for x in CHM.find({'tenant_id': T, 'staff': sid, 'chat': gid}, {'_id': 0}).sort('ts', -1).limit(lim)]
            nm = next((x.get('chat_name') for x in []), None) or (await CHM.find_one({'tenant_id': T, 'staff': sid, 'chat': gid, 'chat_name': {'$ne': ''}}, {'chat_name': 1}) or {}).get('chat_name')
            return J(200, {'read_only': True, 'group': {'id': gid, 'name': nm or gid.split('@')[0], 'kind': 'channel' if gid.endswith('@newsletter') else 'group'}, 'messages': M[::-1]})
    return J(405, {'error': 'method not allowed'})

async def mail_api(req, p, method, T, actor):
    """actor: ('owner', email, role) | ('master', None) | ('bot', bot_id). Only the workspace owner sees its mailboxes (🧰 Tools → Mailbox); a staff token only its own."""
    if actor[0] == 'owner' and actor[2] != 'owner': return J(403, {'error': 'workspace owner only'})
    boxes = {**mail_cfg().get(T, {}), **await TACC.mail_boxes(sys.modules[__name__], T)}  # mailboxes connected in Agent Settings win
    allowed = {k: v for k, v in boxes.items() if actor[0] != 'bot' or k == actor[1]}
    parts = [x for x in p.split('/')[3:] if x]
    if not parts:
        if method != 'GET': return J(405, {'error': 'GET only'})
        return J(200, {'mailboxes': [mail_pub(k, v) for k, v in allowed.items()]})
    bid = parts[0]; box = allowed.get(bid)
    if not box: return J(404, {'error': 'no mailbox for this staff'})
    try: box = await TACC.ready(sys.modules[__name__], box)  # Google/Microsoft sign-in: a fresh access token
    except TACC.ToolError as e: return J(e.code if e.code in (400, 503) else 502, {'error': 'mailbox sign-in: ' + str(e)})
    q = req.query_params; folder = _s(q.get('folder') or 'INBOX', 120)
    try:
        if len(parts) == 2 and parts[1] == 'settings':
            if method == 'GET':
                cur = await mail_settings(T, bid, box); why = mail_name_check(cur['from_name'])
                return J(200, {**cur, 'name_ok': not why, 'reasons': why, 'suggestion': await mail_suggest(T, bid, box)})
            if method not in ('PUT', 'POST'): return J(405, {'error': 'GET or PUT'})
            o = await jbody(req) or {}
            if not isinstance(o, dict): return J(400, {'error': 'need JSON body'})
            cur = await mail_settings(T, bid, box); nm = re.sub(r'\s+', ' ', str(o.get('from_name', cur['from_name']) or '')).strip(); sig = str(o.get('signature', cur['signature']) or '').replace('\r', '')[:1000]
            why = mail_name_check(nm)
            if why: return J(400, {'error': 'sender name not accepted', 'reasons': why, 'suggestion': await mail_suggest(T, bid, box)})
            by = actor_of(('owner', actor[1], T)) if actor[0] == 'owner' else actor[0] + ':' + str(actor[1])
            await MSET.update_one({'tenant_id': T, 'staff': bid}, {'$set': {'tenant_id': T, 'staff': bid, 'from_name': nm, 'signature': sig, 'updated': now_ms(), 'updated_by': by}}, upsert=True)
            return J(200, {**(await mail_settings(T, bid, box)), 'name_ok': True, 'reasons': []})
        if len(parts) == 2 and parts[1] == 'check':
            if method != 'POST': return J(405, {'error': 'POST only'})
            o = await jbody(req, 100000) or {}; cur = await mail_settings(T, bid, box); why = mail_name_check(cur['from_name'])
            if not isinstance(o, dict): return J(400, {'error': 'need JSON body'})
            body = str(o.get('body') or ''); body_s = body + ('\n\n' + cur['signature'] if cur['signature'] and cur['signature'].strip() not in body else '')
            rules = mail_rules(o.get('subject'), body_s, why)
            ai = await asyncio.to_thread(mail_ai_review, cur['from_name'], _s(o.get('subject'), 300), body_s, rules) if o.get('ai', True) else None
            bad = sum(not r['ok'] for r in rules)
            verdict = (ai or {}).get('verdict') or ('Looks good' if bad == 0 else 'Could land in spam' if bad <= 2 else 'Likely spam')
            return J(200, {'verdict': verdict, 'rules': rules, 'ai': ai, 'ai_available': bool(_ai_key()), 'from_name': cur['from_name'], 'name_ok': not why, 'signature_added': body_s != body})
        if len(parts) == 2 and parts[1] == 'send':
            if method != 'POST': return J(405, {'error': 'POST only'})
            mode = 'on' if actor[0] == 'owner' else (await mail_settings(T, bid, box))['send_mode']
            if mode == 'off': return J(403, {'error': 'agent sending disabled until owner approves', 'agent_send_enabled': False})
            o = await jbody(req, 12_000_000)  # attachments (base64) included
            if not isinstance(o, dict): return J(400, {'error': 'need JSON body (attachments: 8 MB at most in total)'})
            if mode == 'approve':  # the agent's own skill token knows which chat asked: the approval goes there
                d = await SWR.skill_token_doc(sys.modules[__name__], req, 'mail') if actor[0] == 'bot' else None
                return J(*await mail_ask(T, bid, box, o, (d or {}).get('chat')))
            return J(*await mail_send_now(T, bid, box, o, actor_of(('owner', actor[1], T)) if actor[0] == 'owner' else actor[0] + ':' + str(actor[1])))
        if len(parts) == 2 and parts[1] == 'folders' and method == 'GET':
            def fo():
                m = _imap(box)
                try:
                    fs = _folders(m)
                    return {'folders': [_u7dec(f['name']) for f in fs], 'drafts': _drafts(m), 'gmail': _is_gmail(m),
                            'parents': [_u7dec(f['name']) for f in fs if '\\Noselect' in f['flags']]}  # e.g. 'GP' above 'GP / Apple Stores': not a label of its own
                finally: m.logout()
            return J(200, await asyncio.to_thread(fo))
        if len(parts) == 2 and parts[1] == 'messages' and method == 'GET':
            try: page, size = max(1, int(q.get('page') or 1)), min(50, max(1, int(q.get('size') or 20)))
            except ValueError: return J(400, {'error': 'page/size must be numbers'})
            return J(200, await asyncio.to_thread(mail_list, box, folder, page, size, q.get('unread') in ('1', 'true')))
        if len(parts) >= 3 and parts[1] == 'messages' and parts[2].isdigit():
            uid = int(parts[2])
            if len(parts) == 3 and method == 'GET':
                r = await asyncio.to_thread(mail_read, box, folder, uid, q.get('mark') in ('1', 'true'))
                return J(200, r) if r else J(404, {'error': 'message not found'})
            if len(parts) == 4 and parts[3] == 'labels' and method == 'POST':  # Gmail: {folder?, add: [names], remove: [names], archive: bool}
                o = await jbody(req) or {}
                if not isinstance(o, dict): return J(400, {'error': 'need JSON body'})
                ls = lambda v: [_s(x, 200) for x in (v if isinstance(v, list) else [v] if v else [])][:20]
                try: r = await asyncio.to_thread(mail_labels, box, _s(o.get('folder') or folder, 120), uid, ls(o.get('add')), ls(o.get('remove')), o.get('archive') is True)
                except MailLabelError as e: return J(400, {'error': str(e)})
                return J(200, r) if r else J(404, {'error': 'message not found in that folder'})
            if len(parts) == 4 and parts[3] == 'read' and method == 'POST':
                o = await jbody(req) or {}; ok = await asyncio.to_thread(mail_flag, box, _s(o.get('folder') or folder, 120), uid, o.get('seen', True) is not False)
                return J(200 if ok else 404, {'ok': ok})
        if len(parts) == 2 and parts[1] == 'drafts' and method == 'POST':
            o = await jbody(req, 12_000_000)  # attachments (base64) included
            if not isinstance(o, dict) or not (o.get('subject') or o.get('body')): return J(400, {'error': 'need subject or body (attachments: 8 MB at most in total)'})
            box = {**box, 'name': (await mail_settings(T, bid, box))['from_name']}
            return J(201, await asyncio.to_thread(mail_draft, box, o))
        if len(parts) == 3 and parts[1] == 'drafts' and parts[2].isdigit() and method == 'DELETE':
            ok = await asyncio.to_thread(mail_del_draft, box, int(parts[2])); return J(200 if ok else 404, {'deleted': ok})
    except ValueError as e: return J(404, {'error': str(e)})
    except FileNotFoundError: return J(503, {'error': 'mailbox credentials not installed on the server'})
    except imaplib.IMAP4.error: return J(502, {'error': 'mail server refused the login or command'})
    except Exception as e: print('mail:', type(e).__name__, flush=True); return J(502, {'error': 'mail server unavailable'})
    return J(404, {'error': 'unknown mail endpoint'})
_ML = [['en-US-EmmaMultilingualNeural', 'Emma — multilingual female'], ['en-US-AndrewMultilingualNeural', 'Andrew — multilingual male']]
MP3_KBPS = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
def mp3_ms(b):
    """Length of a constant-bitrate MP3 from its first frame header (MPEG-1/2 layer III); 0 when it cannot tell."""
    i = 10 + ((b[6] & 127) << 21 | (b[7] & 127) << 14 | (b[8] & 127) << 7 | (b[9] & 127)) if b[:3] == b'ID3' and len(b) > 10 else 0
    while i + 4 <= len(b):
        if b[i] == 0xFF and b[i + 1] & 0xE0 == 0xE0:
            mpeg1, idx = b[i + 1] & 0x08, b[i + 2] >> 4
            kbps = MP3_KBPS[idx] if mpeg1 and 0 < idx < 15 else (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)[idx] if 0 < idx < 15 else 0
            return round((len(b) - i) * 8 / kbps) if kbps else 0
        i += 1
    return 0
def spread_words(text, dur):
    """Word timings spread by length over the clip (EverAI gives none; subtitles need them)."""
    ws = text.split(); total = sum(len(w) + 1 for w in ws) or 1; out, t = [], 0
    for w in ws:
        d = dur * (len(w) + 1) / total; out.append([round(t), round(t + d), w]); t += d
    return out
_S = {'type': 'string'}; _F = ('beat', 'visual', 'narration', 'subtitle')
# v198: MP4 render (video_render.py: ffmpeg) as a background job, one at a time on the server; the file sits in GridFS vm_video for 7 days.
# Projects (vm_projects) keep every video's idea, style and storyboard so old ones reopen and re-render without asking the AI again.
import tempfile, unicodedata

# ---- v237: Facebook Post Writer (hire like Video Maker; publish via Buffer OAuth per workspace) ----


from protocol import PROTOCOL, DOCS_HTML
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

async def admin_workspace(owner):
    n = now_ms()  # v103: make sure the Palverse admin workspace exists, owned by the platform owner
    if not await TEN.find_one({'id': ADMIN_T}):
        await TEN.insert_one({'id': ADMIN_T, 'name': ADMIN_T_NAME, 'owner_email': owner, 'created': n, 'settings': await std_settings(), 'admin': True})
        await VER.insert_many([{'tenant_id': ADMIN_T, 'name': '1.0.1', 'status': 'current', 'notes': '', 'order': 1, 'created': n}, {'tenant_id': ADMIN_T, 'name': '1.0.2', 'status': 'upcoming', 'notes': '', 'order': 2, 'created': n}])
    await MEM.update_one({'tenant_id': ADMIN_T, 'email': owner}, {'$setOnInsert': {'tenant_id': ADMIN_T, 'email': owner, 'role': 'owner', 'status': 'active', 'invited_by': 'system', 'created': n}}, upsert=True)
async def setup_workspaces(owner, ws_name, name='', agent=''):
    """First-run setup (accounts.complete_setup): the platform console, and the default workspace (the agents in bots.json) named by
    the person who set Palverse up, owned by them. The self-hosted edition has no console."""
    if not SELF_HOSTED: await admin_workspace(owner)
    n = now_ms()
    if not await TEN.find_one({'id': DEF_T}):
        await TEN.insert_one({'id': DEF_T, 'name': ws_name, 'owner_email': owner, 'created': n, **({} if SELF_HOSTED else {'onboarding_pending': True}),
                              'settings': dict(SELF_DESIGN) if SELF_HOSTED else {'theme': 'zen', 'ws': 'room', 'style': 'realistic'}})
    else: await TEN.update_one({'id': DEF_T}, {'$set': {'name': ws_name}})
    await MEM.update_one({'tenant_id': DEF_T, 'email': owner}, {'$setOnInsert': {'tenant_id': DEF_T, 'email': owner, 'role': 'owner', 'status': 'active',
                         'invited_by': 'setup', 'name': name, 'created': n}}, upsert=True)
    if SELF_HOSTED: await seed_default_staff(DEF_T, agent)  # its one agent, the boss (bots.json is not read)
    if not await VER.count_documents({'tenant_id': DEF_T}):
        await VER.insert_many([{'tenant_id': DEF_T, 'name': '1.0.0', 'status': 'current', 'notes': '', 'order': 1, 'created': n},
                               {'tenant_id': DEF_T, 'name': '1.1.0', 'status': 'upcoming', 'notes': '', 'order': 2, 'created': n}])
@app.on_event('startup')
async def startup():
    global db, EV, CNT, MD, MA, BT, ISS, VER, BP, TEN, MEM, CONN, INV, XB, BA, GFS, GFS_FILES, SR
    db = AsyncIOMotorClient(os.environ['MONGO_URL'], maxPoolSize=5)['palverse']
    EV, CNT, MD, MA = db.events, db.counters, db.models, db.model_assignments
    await db.staff_tasks.create_index([('tenant_id', 1), ('bot', 1), ('task_id', 1), ('attempt_id', 1)], unique=True)
    await db.staff_tasks.create_index([('tenant_id', 1), ('bot', 1), ('state', 1), ('updated', -1)])
    try: await db.metric_points.create_index([('tenant_id', 1), ('metric_id', 1), ('ts', -1)]); await db.metric_keys.create_index([('hash', 1)], unique=True); await db.metric_keys.create_index([('tenant_id', 1)], unique=True)
    except Exception as e: print('metric index', e, flush=True)
    ISS, VER = db.issues, db.versions; await ISS.create_index([('id', 1)], unique=True); await ISS.create_index([('status', 1)]); await VER.create_index([('tenant_id', 1), ('name', 1)], unique=True)
    TEN, MEM = db.tenants, db.memberships; await TEN.create_index([('id', 1)], unique=True); await MEM.create_index([('tenant_id', 1), ('email', 1)], unique=True); await MEM.create_index([('email', 1)])
    await ISS.create_index([('tenant_id', 1), ('id', -1)]); await EV.create_index([('tenant_id', 1), ('ts', -1)])
    for T in await tenant_ids():
        if not await VER.count_documents({'tenant_id': T}):
            await VER.insert_many([{'tenant_id': T, 'name': '1.0.1', 'status': 'current', 'notes': '', 'order': 1, 'created': now_ms()}, {'tenant_id': T, 'name': '1.0.2', 'status': 'upcoming', 'notes': '', 'order': 2, 'created': now_ms()}])
    SR = db.signup_requests; await SR.create_index([('email', 1)], unique=True); await SR.create_index([('status', 1), ('created', -1)])
    CONN, INV, XB = db.bot_conn, db.invites, db.bots_extra; await CONN.create_index([('bot', 1)], unique=True); await INV.create_index([('hash', 1)], unique=True)
    async for xb in XB.find({}, {'_id': 0}): add_bot(xb)
    BP = db.bot_profiles
    global CHAT, BMG
    CHAT, BMG = db.chat, db.bot_managers; await CHAT.create_index([('tenant_id', 1), ('id', -1)]); await CHAT.create_index([('id', 1)], unique=True); await BMG.create_index([('tenant_id', 1), ('bot', 1)], unique=True)
    async for pr in BP.find({}, {'_id': 0}): apply_profile(pr)
    BA = db.bot_archive
    global MS, MSET, CHF, CHM, CHS, TBC, TBL, TBK; TBC = db.ch_send_chats; await TBC.create_index([('tenant_id', 1), ('staff', 1), ('chat_id', 1)], unique=True); TBK = db.ch_bot_chats; await TBK.create_index([('tenant_id', 1), ('staff', 1), ('bot', 1), ('chat_id', 1)], unique=True); TBL = db.ch_send_log; await TBL.create_index([('tenant_id', 1), ('staff', 1), ('at', -1)]); CHM = db.ch_messages; await CHM.create_index([('tenant_id', 1), ('staff', 1), ('chat', 1), ('id', 1)], unique=True); await CHM.create_index([('tenant_id', 1), ('staff', 1), ('chat', 1), ('ts', -1)]); await CHM.create_index('expire_at', expireAfterSeconds=0); CHS = db.ch_settings; CHF = db.ch_follow; await CHF.create_index([('tenant_id', 1), ('staff', 1), ('provider', 1), ('group', 1)], unique=True); MSET = db.mail_settings; await MSET.create_index([('tenant_id', 1), ('staff', 1)], unique=True); MS = db.mail_sends; await MS.create_index([('tenant_id', 1), ('staff', 1), ('at', -1)])  # v106: send log (no bodies)
    GFS = BS.FileBucket(db, 'issue_images'); GFS_FILES = db['issue_images.files']  # rows as GridFS had them; bytes in PV_FILES_DIR
    async for a in BA.find({'archived': True}, {'_id': 0}):
        if not archive_local(a['bot']): ARCH[a['bot']] = {'id': a['bot'], 'name': a.get('name'), 'tenant': a.get('tenant')}
    BT = db.bot_tokens; await BT.create_index([('hash', 1)], unique=True); await BT.create_index([('bot', 1)])
    await db.transcript_hires.create_index('tenant_id', unique=True)
    await db.transcript_jobs.create_index([('tenant_id', 1), ('created', -1)])
    await db.transcript_jobs.create_index('tenant_id', unique=True, partialFilterExpression={'active': True})
    await SWR.ensure_indexes(sys.modules[__name__])  # staff wiring: channel + brain per staff
    await AMG.ensure_indexes(sys.modules[__name__])  # one-time secure input links (agent_manage.py)
    await AQK.ensure_indexes(sys.modules[__name__])  # agents asking each other (agent_ask.py)
    await WHK.ensure_indexes(sys.modules[__name__])  # agents' webhooks and their events (webhooks.py)
    await PFL.ensure_indexes(sys.modules[__name__])  # agents' public files (public_files.py)
    await DEVS.ensure_indexes(sys.modules[__name__])  # computers paired with the desktop agent (devices.py)
    await AUT.ensure_indexes(sys.modules[__name__])  # agent automations (scheduled tasks)
    await MCPP.ensure_indexes(sys.modules[__name__])  # workspace MCP pool
    global VMH; VMH = db.vm_hires; await VMH.create_index([('tenant_id', 1), ('status', 1)])  # v213
    global VMK, VMA; VMK = db.vm_keys; await VMK.create_index([('tenant_id', 1)], unique=True)  # v196: Video Maker
    VMA = db.vm_audio; await VMA.create_index([('tenant_id', 1), ('id', 1)], unique=True); await VMA.create_index([('tenant_id', 1), ('created', -1)]); await VMA.create_index('expire_at', expireAfterSeconds=0)
    global BCF, BAC, BLG, BSE; BCF, BAC, BLG, BSE = db.bill_config, db.bill_accounts, db.bill_ledger, db.bill_sessions  # v203 billing (mock)
    await BAC.create_index([('tenant_id', 1)], unique=True); await BAC.create_index([('stripe_sub', 1)], sparse=True); await BLG.create_index([('tenant_id', 1), ('ts', -1)]); await BSE.create_index([('id', 1)], unique=True); await BSE.create_index([('tenant_id', 1), ('paid', -1)])
    global VMI; VMI = db.vm_images; await VMI.create_index([('tenant_id', 1), ('id', 1)], unique=True); await VMI.create_index([('tenant_id', 1), ('created', -1)])  # v199
    global VMP, VMR, VMG; VMP = db.vm_projects; await VMP.create_index([('tenant_id', 1), ('id', 1)], unique=True); await VMP.create_index([('tenant_id', 1), ('updated', -1)])  # v198
    VMR = db.vm_render; await VMR.create_index([('tenant_id', 1), ('id', 1)], unique=True); await VMR.create_index([('created', 1)]); VMG = BS.FileBucket(db, 'vm_video')
    await VMR.update_many({'status': {'$in': ['queued', 'running']}}, {'$set': {'status': 'failed', 'error': 'the server restarted during the render — render again'}})
    global FPH, FPB, FPP, FPI, FPO
    FPH = db.fp_hires; await FPH.create_index([('tenant_id', 1), ('status', 1)])  # v237 Facebook Post Writer
    FPB = db.fp_buffer; await FPB.create_index([('tenant_id', 1)], unique=True)
    FPP = db.fp_posts; await FPP.create_index([('tenant_id', 1), ('id', 1)], unique=True); await FPP.create_index([('tenant_id', 1), ('created', -1)])
    FPI = db.fp_images; await FPI.create_index([('tenant_id', 1), ('id', 1)], unique=True); await FPI.create_index([('tenant_id', 1), ('created', -1)])
    FPO = db.fp_oauth; await FPO.create_index([('state', 1)], unique=True); await FPO.create_index('expire_at', expireAfterSeconds=0)
    await MA.create_index([('staff', 1)], unique=True)
    for m in MODELS: await MD.update_one({'id': m['id']}, {'$set': m}, upsert=True)
    await MD.delete_many({'id': {'$nin': ['m1', 'f1']}})
    for b in BOTS:
        for st in b.get('staffList') or []:
            n = re.sub(r'\s*\(example\)\s*', '', str(st.get('name') or ''), flags=re.I).strip()
            if n: await MA.update_one({'staff': n}, {'$setOnInsert': {'staff': n, 'model': 'f1' if FEM.search(n) else 'm1'}}, upsert=True)
    await EV.create_index([('ts', -1)]); await EV.create_index([('bot', 1), ('ts', -1)]); await EV.create_index([('id', 1)], unique=True)
    mx = await EV.find().sort('id', -1).limit(1).to_list(1)
    if mx: await CNT.update_one({'_id': 'events'}, {'$max': {'seq': mx[0]['id']}}, upsert=True)
    import accounts as ACC
    await ACC.ensure_indexes(sys.modules[__name__])
    import app_chat as APC; await APC.ensure_indexes(sys.modules[__name__])
    global OWNER_EMAIL
    OWNER_EMAIL = await ACC.load_owner(sys.modules[__name__])
    if not OWNER_EMAIL: ACC.setup_token(sys.modules[__name__])  # first run: every page goes to /setup
    elif not SELF_HOSTED: await admin_workspace(OWNER_EMAIL)
    elif not any(BOT_T.get(b['id']) == DEF_T for b in BOTS):  # set up before the edition had its own agent: give it the boss
        await TEN.update_one({'id': DEF_T}, {'$unset': {'default_staff': ''}}); await seed_default_staff(DEF_T)
    if SELF_HOSTED and OWNER_EMAIL:  # an install set up earlier: the fixed design, and no setup wizard
        await TEN.update_many({}, {'$set': {f'settings.{k}': v for k, v in SELF_DESIGN.items()}, '$unset': {'onboarding_pending': ''}})
    asyncio.create_task(pinger()); asyncio.create_task(idle_watch())
    if os.environ.get('PV_WORKERS', '1') != '0':  # PV_WORKERS=0: a local copy runs no background jobs
        asyncio.create_task(SWR.webhooks_migrate(sys.modules[__name__]))  # Telegram bots still in the old polling mode -> webhooks
        if SELF_HOSTED: asyncio.create_task(SWR.poll_watch(sys.modules[__name__]))  # bots of an install Telegram cannot reach (http): polling
        asyncio.create_task(AUT.watch(sys.modules[__name__]))  # agent automations: only here, so a local copy never fires them twice
        asyncio.create_task(files_watch())  # voice clip files whose rows the TTL index removed
        asyncio.create_task(tg_watch())
    else: print('PV_WORKERS=0: background jobs are off', flush=True)
    print('palverse-api (python/mongo) listening on :80', flush=True)

SEC_HEADERS = {'x-content-type-options': 'nosniff', 'x-frame-options': 'SAMEORIGIN', 'referrer-policy': 'strict-origin-when-cross-origin',
               **({'strict-transport-security': 'max-age=31536000'} if ORIGINS and all(o.startswith('https://') for o in ORIGINS) else {})}
def send(code, body=b'', h=None):  # every response: no MIME sniffing, no framing by other sites, no full URLs to other sites, https only
    r = Response(content=body, status_code=code, headers={**SEC_HEADERS, **(h or {})})
    return r
def J(code, o): return send(code, dumps(o), {'content-type': 'application/json', 'cache-control': 'no-store'})
async def jbody(req, lim=8192):
    b = b''
    async for chunk in req.stream():
        b += chunk
        if len(b) > lim: return None
    try: return json.loads(b)
    except Exception: return None
def bearer_ok(req):
    a = req.headers.get('authorization', ''); return a.startswith('Bearer ') and eq(a[7:].strip(), TOKEN)
RATE_N, RATE_WIN = 60, 60000
rate: dict = {}
def rate_ok(key):
    n = now_ms(); t = [x for x in rate.get(key, []) if n - x < RATE_WIN]
    if len(t) >= RATE_N: rate[key] = t; return False
    t.append(n); rate[key] = t; return True
async def token_auth(req):
    """-> ('master', None, T) | ('bot', bot_id, T) | None. Bot tokens are stored only as sha256 hex in bot_tokens; a bot's tenant is its bots.json tenant."""
    a = req.headers.get('authorization', '') or ('Bearer ' + req.headers['x-api-key'] if req.headers.get('x-api-key') else '')  # v94: X-API-Key alias
    if not a.startswith('Bearer '): return None
    t = a[7:].strip()
    if not t: return None
    if eq(t, TOKEN):
        mt = req.headers.get('x-tenant') or DEF_T
        return ('master', None, mt) if await TEN.find_one({'id': mt}) else None
    d = await BT.find_one({'hash': hashlib.sha256(t.encode()).hexdigest(), 'revoked': False})
    if d and d['bot'] in BOT_T: await note_client(req, d['bot'])
    return ('bot', d['bot'], BOT_T.get(d['bot'], DEF_T)) if d and d['bot'] in BOT_T else None
CLIENT_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._/+-]{0,39}$')
async def note_client(req, bid, client=None):
    """v76: remember what a bot runs in (self-reported client), its User-Agent and IP (IP shown to owner/admin only)."""
    try:
        c = client or req.headers.get('x-palverse-client') or req.query_params.get('client')
        c = c.strip() if isinstance(c, str) else None
        ip = client_ip(req)
        st = {'ua': (req.headers.get('user-agent') or '')[:200], 'ip': ip, 'ts': now_ms(), 'tenant_id': BOT_T.get(bid, DEF_T)}
        if c and CLIENT_RE.match(c): st['client'] = c; st['client_ts'] = st['ts']
        await db.bot_clients.update_one({'bot': bid}, {'$set': st}, upsert=True)
    except Exception: pass
def rl_key(req):
    return hashlib.sha256((req.headers.get('authorization', '') or req.headers.get('x-api-key', '')).encode()).hexdigest()
def too_many():
    r = J(429, {'error': 'rate limit: 60 requests per minute per token'}); r.headers['retry-after'] = '60'; return r
def parse_ts(v):
    if not isinstance(v, str): return None
    try:
        d = datetime.fromisoformat(v.replace('Z', '+00:00'))
        if d.tzinfo is None: d = d.astimezone()
        return int(d.timestamp() * 1000)
    except Exception: return None

# ---- v94: pushed metrics (per tenant, last MET_KEEP points per metric) ----
MET_ID = re.compile(r'^[a-z0-9_]{1,32}$'); MET_KEEP, MET_MAX_IDS, MET_BATCH = 100, 50, 20
MET_RL: dict = {}
def met_rate(key):  # 30 push requests / minute per token (on top of the 60/min general limit)
    n = now_ms(); t = [x for x in MET_RL.get(key, []) if n - x < 60000]
    if len(t) >= 30: MET_RL[key] = t; return False
    t.append(n); MET_RL[key] = t; return True
def met_num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)): return None
    v = float(v); return v if math.isfinite(v) and abs(v) < 1e15 else None
async def metrics_latest(T):
    out = {}
    async for d in db.metric_points.aggregate([{'$match': {'tenant_id': T}}, {'$sort': {'ts': -1}}, {'$group': {'_id': '$metric_id', 'd': {'$first': '$$ROOT'}}}]):
        x = d['d']; out[d['_id']] = {'value': x['value'], 'unit': x.get('unit'), 'target': x.get('target'), 'ts': x['ts'], 'source': x.get('source', 'agent'), 'agent_id': x.get('agent_id'), 'label': x.get('label'), 'icon': x.get('icon'), 'order': x.get('order'), 'description': x.get('description')}
    return out
async def mkey_auth(req):  # v153: per-workspace push-only metrics key (pv_live_...), stored as sha256 + AES-GCM copy
    a = req.headers.get('authorization', '') or ('Bearer ' + req.headers['x-api-key'] if req.headers.get('x-api-key') else '')
    t = a[7:].strip() if a.startswith('Bearer ') else ''
    if not t.startswith('pv_live_'): return None
    d = await db.metric_keys.find_one({'hash': hashlib.sha256(t.encode()).hexdigest()})
    return ('mkey', None, d['tenant_id']) if d and d['tenant_id'] != ADMIN_T else None
async def mkey_get(T, rotate=False):
    d = None if rotate else await db.metric_keys.find_one({'tenant_id': T})
    k = dec_key(d['enc']) if d and d.get('enc') else None
    if k: return k
    if not _AES: return None
    k = 'pv_live_' + secrets.token_urlsafe(24)
    await db.metric_keys.update_one({'tenant_id': T}, {'$set': {'hash': hashlib.sha256(k.encode()).hexdigest(), 'enc': enc_key(k), 'created': now_ms()}}, upsert=True)
    return k
async def metrics_api(req, p, method, au):
    T = au[2]
    if p == '/api/metrics' and method == 'GET':
        h = req.query_params.get('history')
        if h:
            if not MET_ID.match(h): return J(400, {'error': 'bad metric_id'})
            pts = await db.metric_points.find({'tenant_id': T, 'metric_id': h}, {'_id': 0, 'value': 1, 'ts': 1, 'target': 1, 'agent_id': 1}).sort('ts', -1).to_list(MET_KEEP)
            return J(200, {'metric_id': h, 'points': pts})
        return J(200, {'tenant': T, 'metrics': await metrics_latest(T)})
    if p == '/api/metrics/push' and method == 'POST':
        if not met_rate('m:' + rl_key(req)): return J(429, {'error': 'rate limit: 30 metric pushes per minute per key'})
        o = await jbody(req)
        items = o.get('metrics') if isinstance(o, dict) and isinstance(o.get('metrics'), list) else [o] if isinstance(o, dict) else None
        if not items or len(items) > MET_BATCH: return J(400, {'error': f'body must be one metric object or {{"metrics":[...]}} with 1..{MET_BATCH} items'})
        rows, n = [], now_ms()
        for i, x in enumerate(items):
            if not isinstance(x, dict): return J(400, {'error': f'item {i}: not an object'})
            mid, v = x.get('metric_id'), met_num(x.get('value'))
            if not isinstance(mid, str) or not MET_ID.match(mid): return J(400, {'error': f'item {i}: metric_id must match ^[a-z0-9_]{{1,32}}$ (SaaS: mrr, signups, churn, uptime, ai_spend)'})
            if v is None: return J(400, {'error': f'item {i}: value must be a finite number'})
            tg = x.get('target'); tg = met_num(tg) if tg is not None else None
            if x.get('target') is not None and tg is None: return J(400, {'error': f'item {i}: target must be a number'})
            u = x.get('unit'); u = CTRL.sub('', u).strip()[:8] if isinstance(u, str) else None
            t = parse_ts(x.get('ts')); ts = min(t, n) if t is not None else n
            lb = x.get('label'); ic = x.get('icon'); od = x.get('order')  # v153: top-bar chip fields
            if lb is not None and (not isinstance(lb, str) or not 1 <= len(CTRL.sub('', lb).strip()) <= 24): return J(400, {'error': f'item {i}: label must be 1-24 characters'})
            if ic is not None and (not isinstance(ic, str) or not ic.strip() or len(ic.strip().encode()) > 16 or len(ic.strip()) > 4 or any(ch.isalnum() or ch.isspace() for ch in ic.strip())): return J(400, {'error': f'item {i}: icon must be one emoji'})
            ds = x.get('description')  # v192: optional one-line explanation shown in the chip popover
            if ds is not None and not isinstance(ds, str): return J(400, {'error': f'item {i}: description must be a string'})
            ds = CTRL.sub('', ds).strip()[:200] or None if isinstance(ds, str) else None
            if od is not None and (isinstance(od, bool) or not isinstance(od, int) or not 1 <= od <= 5): return J(400, {'error': f'item {i}: order must be an integer 1-5'})
            rows.append({'tenant_id': T, 'metric_id': mid, 'value': v, 'unit': u, 'target': tg, 'ts': ts, 'created': n, 'source': 'agent' if au[0] == 'bot' else 'api' if au[0] == 'mkey' else 'admin', 'agent_id': au[1] if au[0] == 'bot' else 'workspace-key' if au[0] == 'mkey' else 'master', 'label': CTRL.sub('', lb).strip() if lb else None, 'icon': ic.strip() if ic else None, 'order': od, 'description': ds})
        ids = set(await db.metric_points.distinct('metric_id', {'tenant_id': T}))
        if len(ids | {r['metric_id'] for r in rows}) > MET_MAX_IDS: return J(400, {'error': f'max {MET_MAX_IDS} distinct metrics per workspace'})
        await db.metric_points.insert_many(rows)
        for mid in {r['metric_id'] for r in rows}:
            old = await db.metric_points.find({'tenant_id': T, 'metric_id': mid}, {'_id': 1}).sort('ts', -1).skip(MET_KEEP).to_list(None)
            if old: await db.metric_points.delete_many({'_id': {'$in': [d['_id'] for d in old]}})
        broadcast('metrics', {'ts': n}, T)
        return J(201, {'ok': True, 'stored': len(rows), 'metrics': [r['metric_id'] for r in rows]})
    return None

async def std_settings():  # v97: new workspaces start with the default workspace's current design (theme / layout / character style)
    if SELF_HOSTED: return dict(SELF_DESIGN)
    d = ((await TEN.find_one({'id': DEF_T}, {'settings': 1})) or {}).get('settings') or {}
    return {k: d[k] for k in ('theme', 'ws', 'style') if k in d} or {'theme': 'zen', 'ws': 'room', 'style': 'realistic'}

COOKIE = '; Max-Age={}; Path=/; HttpOnly; SameSite=Lax' + ('; Secure' if ORIGINS and all(o.startswith('https://') for o in ORIGINS) else '')  # plain http (no domain yet): browsers drop Secure cookies

# v212: what each plan allows. A plan may set its own `limits`; otherwise id "free" gets LIM_FREE and every paid plan LIM_PAID.
# Our own workspaces (plan_exempt) have no limits. Existing things over a limit stay; only adding more is refused.
PLAN_LIM = (('agents', 'AI agents (yours + built-in)', 0, 10000), ('members', 'Members (you included)', 1, 10000), ('issues_day', 'New issues a day', 1, 1_000_000),
            ('yt_channels', 'YouTube channels in Customer Insights', 0, 100), ('yt_every_h', 'YouTube checked every (hours)', 1, 168))
LIM_FREE = {'agents': 5, 'members': 1, 'issues_day': 10, 'yt_channels': 3, 'yt_every_h': 12}
LIM_PAID = {'agents': 25, 'members': 10, 'issues_day': 100, 'yt_channels': 30, 'yt_every_h': 6}
# v226: a higher plan always allows more; plans not listed here use LIM_PAID. v227: YouTube 3 / 10 / 30 / 100 channels; the quota guard in in_round protects the shared Google key.
LIM_DEF = {'free': LIM_FREE, 'starter': {'agents': 10, 'members': 3, 'issues_day': 50, 'yt_channels': 10, 'yt_every_h': 8}, 'pro': LIM_PAID,
           'business': {'agents': 100, 'members': 50, 'issues_day': 500, 'yt_channels': 100, 'yt_every_h': 6}}
def plan_lim(p): d = LIM_DEF.get(p['id'], LIM_PAID); L = p.get('limits') or {}; return {k: L.get(k, d[k]) for k in d}
async def hire_block(T, kind, plat=False):  # console: which built-in AI staff a workspace may hire (the platform owner always may)
    if plat or await TADM.allowed(sys.modules[__name__], T, 'hire', kind): return None
    return J(403, {'error': f'{dict(TADM.HIRES)[kind]} is not available for this workspace. Ask Palverse to turn it on.'})
async def plan_exempt(T):  # v212: the platform's own workspaces (and any marked plan_exempt) have no plan limits
    if T in (DEF_T, ADMIN_T): return True
    if await MEM.find_one({'tenant_id': T, 'email': OWNER_EMAIL, 'role': 'owner'}, {'_id': 1}): return True
    return bool((await TEN.find_one({'id': T}, {'plan_exempt': 1}) or {}).get('plan_exempt'))
async def plan_of(T):  # -> (plan, limits) or (None, None) when exempt
    if await plan_exempt(T): return None, None
    return None, None  # no plan limits
async def usage_of(T):  # the Usage panel's numbers for one workspace: plan limits, resources and team counts (None limits = no limits)
    _, L = await plan_of(T)
    return {'resources': await RL.usage(sys.modules[__name__], T), 'limits': L,
            'usage': {'agents': len(tids(T)), 'members': await MEM.count_documents({'tenant_id': T, 'status': {'$in': ['active', 'invited']}}),
                      'issues_day': await ISS.count_documents({'tenant_id': T, 'created': {'$gte': utc_day0()}}),
                                        'yt_channels': 0}}
def J_up(code, msg, **extra):  # v212: a plan limit was reached; the page shows the upgrade popup for any response carrying x-palverse-upgrade
    return send(code, dumps({'error': msg, 'upgrade': True, **extra}), {'content-type': 'application/json', 'cache-control': 'no-store', 'x-palverse-upgrade': '1'})
def utc_day0(): n = now_ms(); return n - n % 86400000
async def plan_block(T, what, adding=1):
    """None when T may add `adding` more of `what` (agents | members | issues_day | yt_channels), else the refusal response."""
    p, L = await plan_of(T)
    if not p: return None
    if what == 'agents': used = len(tids(T))
    elif what == 'members': used = await MEM.count_documents({'tenant_id': T, 'status': {'$in': ['active', 'invited']}})
    elif what == 'issues_day': used = await ISS.count_documents({'tenant_id': T, 'created': {'$gte': utc_day0()}})
    else: used = 0
    if used + adding <= L[what]: return None
    nm = dict((k, l) for k, l, *_ in PLAN_LIM)[what]; up = ' Upgrade your plan for more.' if p['id'] == 'free' else ''
    msg = {'agents': f'The {p["name"]} plan allows {L[what]} AI agents (built-in ones count too).', 'members': f'The {p["name"]} plan allows {L[what]} member{"s" if L[what] != 1 else ""} (you included).',
           'issues_day': f'The {p["name"]} plan allows {L[what]} new issues a day; more can be added after midnight UTC.', 'yt_channels': f'The {p["name"]} plan allows {L[what]} YouTube channel{"s" if L[what] != 1 else ""}.'}[what]
    return J_up(429 if what == 'issues_day' else 402, msg + up, limit=what, allowed=L[what], used=used, name=nm)
async def files_watch():
    while True:  # vm_audio rows expire after 7 days (TTL index); their files go a day later
        try: await BS.sweep('vm_audio', 8 * 86400)
        except Exception as e: print('files_watch error', repr(e), flush=True)
        await asyncio.sleep(3600)

@app.api_route('/{full:path}', methods=['GET', 'HEAD', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS'])
async def handle(req: Request, full: str):
    p, method = req.url.path, req.method
    ip = client_ip(req)
    if p == '/api/events' and method == 'POST':
        au = await token_auth(req)
        if not au: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        o = await jbody(req)
        if au[0] == 'bot' and isinstance(o, dict):
            if not o.get('bot'): o['bot'] = au[1]
            elif o['bot'] != au[1]: return J(403, {'error': 'token may only post for bot ' + au[1]})
            if isinstance(o.get('client'), str): await note_client(req, au[1], o.pop('client'))
        if au[0] == 'master' and isinstance(o, dict) and o.get('bot') in BOT_IDS: await note_client(req, o['bot'], o.pop('client', None) if isinstance(o.get('client'), str) else None)
        if not isinstance(o, dict) or o.get('bot') not in BOT_IDS or o.get('type') not in TYPES:
            return J(400, {'error': 'need bot in ' + ','.join(BOT_IDS) + ' and type in ' + ','.join(TYPES)})
        try: execution_fields = task_fields(o)
        except ValueError as e: return J(400, {'error': str(e)})
        received = now_ms(); t = parse_ts(o.get('ts')); ts = min(t, received) if t is not None else received
        try:
            ev = {'id': await next_id(), 'bot': o['bot'], 'type': o['type'], 'text': str(o.get('text') or '')[:500 if au[0] == 'master' else 200],
                  'staff': str(o['staff'])[:80] if o.get('staff') else None, 'ts': ts, 'received_at': received, **execution_fields}
            T = BOT_T[o['bot']]
            if ev['type'] != 'heartbeat': await EV.insert_one({**ev, 'tenant_id': T})
            await execution_event(T, ev)
            conn_fields = {'last_seen': received}
            if ev['type'] in ('heartbeat', 'idle') or execution_fields: conn_fields.update({'heartbeat_at': received, 'protocol_version': 2})
            if ev['type'] == 'idle': conn_fields['idle_at'] = received
            if ev['type'] == 'task_started' and not execution_fields: conn_fields['untracked_work_at'] = received
            await CONN.update_one({'bot': o['bot']}, {'$set': conn_fields, '$setOnInsert': {'bot': o['bot'], 'connected_at': received}}, upsert=True)
            if ev['type'] != 'heartbeat': broadcast('event', ev, T)
            broadcast('activity', await activity(T, True), T); return J(201, {'ok': True, 'id': ev['id']})
        except Exception as e: print(e, flush=True); return J(500, {'error': 'store failed'})
    if p.startswith('/api/events/') and method == 'DELETE':
        au = await token_auth(req)
        if not au: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        try:
            s = p.split('/')[-1]; v = float(s) if s.strip() else 0.0; i = int(v) if v.is_integer() else v
            if au[0] == 'bot':
                d = await EV.find_one({'id': i}, {'bot': 1})
                if d and d.get('bot') != au[1]: return J(403, {'error': 'token may only delete events of bot ' + au[1]})
            d = await EV.find_one({'id': i}, {'tenant_id': 1}); r = await EV.delete_one({'id': i})
            if d: broadcast('activity', await activity(d.get('tenant_id') or DEF_T, True), d.get('tenant_id') or DEF_T)
            return J(200 if r.deleted_count else 404, {'deleted': r.deleted_count})
        except ValueError: return J(404, {'deleted': 0})
        except Exception: return J(500, {'error': 'delete failed'})
    if p.startswith('/api/tokens/') and method in ('POST', 'DELETE'):
        au = await token_auth(req)
        if not au: return J(401, {'error': 'invalid token'})
        if au[0] != 'master': return J(403, {'error': 'admin (master) token required'})
        bot = p.split('/')[-1]
        if bot not in BOT_IDS: return J(404, {'error': 'unknown bot; use one of ' + ','.join(BOT_IDS)})
        r = await BT.update_many({'bot': bot, 'revoked': False}, {'$set': {'revoked': True, 'revokedAt': now_ms()}})
        if method == 'DELETE': return J(200, {'bot': bot, 'revoked': r.modified_count})
        tok = 'pvb_' + secrets.token_urlsafe(32)
        await BT.insert_one({'bot': bot, 'tenant_id': BOT_T[bot], 'hash': hashlib.sha256(tok.encode()).hexdigest(), 'enc': enc_key(tok), 'created': now_ms(), 'revoked': False})
        return J(201, {'bot': bot, 'token': tok, 'revokedPrevious': r.modified_count, 'note': 'shown once; store it securely'})
    if (p.startswith('/api/issues') or p.startswith('/api/versions')) and req.headers.get('authorization', '').startswith('Bearer '):
        au = await token_auth(req)
        if not au: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        r = await issues_api_told(req, p, method, au)
        if r is not None: return r
    if (p == '/api/chat' or p.startswith('/api/chat/')) and req.headers.get('authorization', '').startswith('Bearer '):
        au = await token_auth(req)
        if not au: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        r = await chat_api(req, p, method, au)
        if r is not None: return r
    if (p == '/api/metrics' and (req.headers.get('authorization', '').startswith('Bearer ') or req.headers.get('x-api-key'))) or p == '/api/metrics/push':
        au = await mkey_auth(req)
        if au and p != '/api/metrics/push': return J(403, {'error': 'workspace metrics key can only POST /api/metrics/push'})
        au = au or await token_auth(req)
        if not au: return J(401, {'error': 'invalid or missing API key (Authorization: Bearer <key> or X-API-Key: <key>)'})
        if not rate_ok(rl_key(req)): return too_many()
        r = await metrics_api(req, p, method, au)
        if r is not None: return r
        return J(405, {'error': 'use GET /api/metrics or POST /api/metrics/push'})
    if p == '/api/media' and req.headers.get('authorization', '').startswith('Bearer '):
        au = await token_auth(req)
        if not au: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        return await media_api(req, p, method, au)
    if (p.startswith('/api/bots') or p == '/api/models/assign') and req.headers.get('authorization', '').startswith('Bearer '):
        au = await token_auth(req)
        if not au: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        r = await bots_api(req, p, method, au)
        if r is not None: return r
    if p == '/api/channels/_ingest' and method == 'POST': return await ch_ingest(req)  # v111: palverse-wa pushes followed messages
    if p.startswith(SWR.HOOK) and method == 'POST': return await SWR.hook(sys.modules[__name__], req, p)  # staff wiring: Telegram etc. call in (checked by their secret)
    if (p == '/api/channels' or p.startswith('/api/channels/')) and (req.headers.get('authorization', '').startswith('Bearer ') or req.headers.get('x-api-key')):
        au = await token_auth(req)  # v110: channels mock; a staff token reaches only its own channels
        if not au: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        if au[0] != 'master' and not await plan_exempt(au[2]): return J(404, {'error': 'not available'})  # v212
        return await ch_api(req, p, method, au[2], ('master', None) if au[0] == 'master' else ('bot', au[1]))
    for pre, scope, fn in (('/api/agent/manage', 'manage', 'manage_api'), ('/api/agent/team', 'team', 'team_api')):  # docs/agent-self-service.md
        if (p == pre or p.startswith(pre + '/')) and req.headers.get('authorization', '').startswith('Bearer pvs_'):
            tok = await SWR.skill_token_doc(sys.modules[__name__], req, scope)  # an agent's own tools / MCP servers; Alex: the team
            if not tok: return J(401, {'error': 'invalid token'})
            if not rate_ok(rl_key(req)): return too_many()
            return await getattr(AMG, fn)(sys.modules[__name__], req, p, method, tok)
    if (p == '/api/agent/colleagues' or p.startswith('/api/agent/colleagues/')) and req.headers.get('authorization', '').startswith('Bearer pvs_'):
        tok = await SWR.skill_token_doc(sys.modules[__name__], req, 'colleagues')  # ask another agent, with its owner's approval (docs/agent-colleagues.md)
        if not tok: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        return await AQK.api(sys.modules[__name__], req, p, method, tok)
    if (p == '/api/agent/issues' or p.startswith('/api/agent/issues/')) and req.headers.get('authorization', '').startswith('Bearer pvs_'):
        tok = await SWR.skill_token_doc(sys.modules[__name__], req, 'issues')  # the issues skill: the workspace's Issues (docs/agent-issues.md)
        if not tok: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        import agent_issues as AIS
        return await AIS.api(sys.modules[__name__], req, p, method, tok)
    if p.startswith('/download/') and p[10:] in DEVS.DOWNLOADS and method in ('GET', 'HEAD'):  # the desktop agent, for anyone (deploy copies them into the site's assets)
        from fastapi.responses import FileResponse
        name = p[10:]; path = ROOT + '/assets/' + name
        if not os.path.isfile(path): return send(404, 'not found')
        return FileResponse(path, media_type=DEVS.DOWNLOADS[name], headers={  # streamed: the app downloads are large
            'cache-control': 'no-cache', 'x-content-type-options': 'nosniff', 'content-disposition': f'attachment; filename="{name}"'})
    if p.startswith('/api/device/') and method in ('GET', 'POST'):  # the desktop agent on a person's computer (its own pvd_ token; desktop-agent/PROTOCOL.md)
        return await DEVS.device_api(sys.modules[__name__], req, p, method)
    if (p == '/api/agent/desktop' or p.startswith('/api/agent/desktop/')) and req.headers.get('authorization', '').startswith('Bearer pvs_'):
        tok = await SWR.skill_token_doc(sys.modules[__name__], req, 'desktop')  # the desktop skill: computers this agent may use
        if not tok: return J(401, {'error': 'invalid token'})
        return await DEVS.agent_api(sys.modules[__name__], req, p, method, tok)
    if p.startswith('/api/webhook/pvw_') and method in ('GET', 'POST', 'PUT', 'PATCH'):  # an agent's webhook, called by an outside service (the secret URL is the permission)
        return await WHK.receive(sys.modules[__name__], req, p, method)
    if (p == '/api/agent/webhooks' or p.startswith('/api/agent/webhooks/')) and req.headers.get('authorization', '').startswith('Bearer pvs_'):
        tok = await SWR.skill_token_doc(sys.modules[__name__], req, 'automation')  # the automations skill: the agent's own webhooks
        if not tok: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        return await WHK.agent_api(sys.modules[__name__], req, p, method, tok)
    if p.startswith('/api/secret/pvk_') and method in ('GET', 'POST'):  # one-time secure input page for a credential (no login: the link is the permission)
        if not rate_ok(rl_key(req)): return too_many()
        return await AMG.secret_page(sys.modules[__name__], req, p, method)
    if p.startswith('/api/agent/automations') and req.headers.get('authorization', '').startswith('Bearer pvs_'):
        tok = await SWR.skill_token_doc(sys.modules[__name__], req, 'automation')  # an agent's automations skill: its own scheduled tasks
        if not tok: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        return await AUT.api(sys.modules[__name__], req, p, method, tok)
    for tool in ('airtable', 'supabase'):  # an agent's Airtable / Supabase skill: per-turn token; the workspace's own account
        if (p == f'/api/{tool}' or p.startswith(f'/api/{tool}/')) and req.headers.get('authorization', '').startswith('Bearer '):
            au = await SWR.skill_token_auth(sys.modules[__name__], req, tool)
            if not au: return J(401, {'error': 'invalid token'})
            if not rate_ok(rl_key(req)): return too_many()
            return await DTOOLS.agent_api(sys.modules[__name__], req, p, method, au[2], tool)
    if (p == '/api/drive' or p.startswith('/api/drive/')) and req.headers.get('authorization', '').startswith('Bearer '):
        d = await SWR.skill_token_doc(sys.modules[__name__], req, 'drive')  # an agent's Drive skill: per-turn token; the workspace's Google account
        if not d: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        return await GDRV.agent_api(sys.modules[__name__], req, p, method, d['tenant_id'], d['staff'], d.get('chat'))  # chat: where Approve goes
    if (p == '/api/mail' or p.startswith('/api/mail/')) and (req.headers.get('authorization', '').startswith('Bearer ') or req.headers.get('x-api-key')):
        au = await token_auth(req)  # v105: staff mailboxes; a staff token reaches only its own mailbox
        au = au or await SWR.skill_token_auth(sys.modules[__name__], req, 'mail')  # an agent's email skill: per-turn token, its own mailbox only
        if not au: return J(401, {'error': 'invalid token'})
        if not rate_ok(rl_key(req)): return too_many()
        return await mail_api(req, p, method, au[2], ('master', None) if au[0] == 'master' else ('bot', au[1]))
    # Learning Center screenshots are public, like the guides themselves.
    if p in ('/assets/learn/marketplace.png', '/assets/learn/usage.png') and method in ('GET', 'HEAD'):
        try:
            with open(f'{ROOT}{p}', 'rb') as fh: data = fh.read()
        except OSError: return send(404, 'not found')
        return send(200, data, {'content-type': 'image/png', 'cache-control': 'public, max-age=300'})
    if p in BRAND_ALIAS or (p.startswith('/brand/') and re.fullmatch(r'/brand/[\w.-]{1,60}', p)):  # v127: public brand assets (needed by /login before sign-in)
        fn = BRAND_ALIAS.get(p) or p[7:]
        try:
            with open(f'{ROOT}/brand/{fn}', 'rb') as fh: data = fh.read()
        except Exception: return send(404, 'not found')
        return send(200, data, {'content-type': BRAND_CT.get(posixpath.splitext(fn)[1], 'application/octet-stream'), 'cache-control': 'public, max-age=86400'})
    if p in ('/docs', '/docs/'): return send(200, DOCS_HTML, {'content-type': CT['.html'], 'cache-control': 'public, max-age=300'})
    if p == '/api/protocol.json': return send(200, dumps(PROTOCOL), {'content-type': 'application/json', 'cache-control': 'public, max-age=300', 'access-control-allow-origin': '*'})
    if p == '/api/mcp/client.json' and method in ('GET', 'HEAD'):  # Palverse's OAuth client ID metadata document (mcp_pool.client_document): public, fetched by MCP sign-in servers
        import mcp_pool as _MP
        return send(200, dumps(_MP.client_document(sys.modules[__name__])), {'content-type': 'application/json', 'cache-control': 'public, max-age=3600', 'access-control-allow-origin': '*'})
    if p == '/api/auth/config': return J(200, {'firebase': {k: FBCFG[k] for k in ('apiKey', 'authDomain', 'projectId', 'appId', 'messagingSenderId', 'storageBucket', 'measurementId') if k in FBCFG}, 'passwordLogin': bool(AUTHCFG.get('passwordLogin')), 'devLogin': DEV_LOGIN, 'password': PASSWORD_LOGIN, 'setup': OWNER_EMAIL is None})
    if p == '/api/auth/firebase' and method == 'POST':
        if limited(ip): return J(429, {'error': 'too many attempts'})
        o = await jbody(req); tok = str((o.get('idToken') if isinstance(o, dict) else None) or '')
        try: em, nm = await verify_fb(tok)
        except ValueError as e: tries.setdefault(ip, []).append(now_ms()); return J(401, {'error': str(e)})
        except Exception as e: print('fb verify', type(e).__name__, flush=True); return J(503, {'error': 'could not verify token right now'})
        ts = await user_tenants(em)
        if not ts: return J(403, {'error': 'no workspace access for ' + em + '; ask a tenant owner to invite you'})
        await MEM.update_many({'email': em, 'status': 'invited'}, {'$set': {'status': 'active', 'joined': now_ms(), **({'name': nm} if nm else {})}})
        if nm: await MEM.update_many({'email': em}, {'$set': {'name': nm}})
        print('google login ok', em, flush=True)
        return send(200, dumps({'ok': True, 'email': em}), {'content-type': 'application/json', 'set-cookie': session_cookie(em)})
    if p == '/api/auth/dev' and method == 'POST' and DEV_LOGIN:  # local development: no Google (DEV_LOGIN is checked at start)
        o = await jbody(req) or {}; em = str(o.get('email') or '').strip().lower() if isinstance(o, dict) else ''
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', em): return J(400, {'error': 'enter an email address'})
        if not await user_tenants(em): return J(403, {'error': f'no workspace for {em} (run the seed, or sign in as PV_OWNER_EMAIL)'})
        return send(200, dumps({'ok': True, 'email': em}), {'content-type': 'application/json', 'set-cookie': session_cookie(em)})
    if p == '/api/login' and method == 'POST':
        return J(410, {'error': 'password login is disabled; use Google sign-in'})  # v57: removed for good
    if p == '/api/logout': return send(302, b'', {'location': '/login?' + ('switch=1' if 'switch=1' in str(req.url.query or '') else 'out=1'), 'set-cookie': 'pv_s=' + COOKIE.format(0), 'cache-control': 'no-store', 'clear-site-data': '"cookies"'})
    if p.startswith('/claim/') and method == 'GET': return send(200, CLAIM_HTML, {'content-type': CT['.html'], 'cache-control': 'no-store', 'referrer-policy': 'no-referrer'})
    if p == '/api/claim' and method == 'POST':
        if limited(ip): return J(429, {'error': 'too many attempts'})
        o = await jbody(req) or {}; ct = str(o.get('token') or ''); h = hashlib.sha256(ct.encode()).hexdigest()
        iv = await INV.find_one({'hash': h})
        if not iv: tries.setdefault(ip, []).append(now_ms()); return J(404, {'error': 'invite not found'})
        if iv['status'] != 'pending': return J(410, {'error': 'this invite was already used or revoked'})
        if now_ms() > iv['expires']: return J(410, {'error': 'this invite has expired'})
        try: em, nm = await verify_fb(str(o.get('idToken') or ''))
        except ValueError as e: return J(401, {'error': str(e)})
        except Exception: return J(503, {'error': 'could not verify sign-in right now'})
        if em != iv['email']: return J(403, {'error': 'sign in with the invited email (' + iv['email'] + ')'})
        iv = await INV.find_one_and_update({'hash': h, 'status': 'pending'}, {'$set': {'status': 'used', 'used_at': now_ms(), 'used_by': em}})
        if not iv: return J(410, {'error': 'this invite was already used'})
        b = next((x for x in BOTS if x['id'] == iv['bot']), None)
        if not b: return J(404, {'error': 'staff no longer exists'})
        d = await BT.find_one({'bot': b['id'], 'revoked': False, 'enc': {'$ne': None}}, sort=[('created', -1)]); key = dec_key(d['enc']) if d else None
        if not key: key = await mint_key(b['id'])
        T = BOT_T[b['id']]
        await MEM.update_one({'tenant_id': T, 'email': em}, {'$setOnInsert': {'tenant_id': T, 'email': em, 'role': 'member', 'invited_by': iv['by'], 'created': now_ms()}, '$set': {'status': 'active', 'joined': now_ms(), **({'name': nm} if nm else {})}}, upsert=True)
        print('invite claimed', b['id'], flush=True)
        return send(200, dumps({'ok': True, 'bot': b['id'], 'name': b.get('name'), 'tenant': T, 'setup': setup_text(b, T, key)}), {'content-type': 'application/json', 'cache-control': 'no-store', 'set-cookie': session_cookie(em)})
    if self_off(p): return J(404, {'error': 'not found'})  # PV_EDITION=self: features of palverse.io only
    if not SITE_PAGES and p in ('/early-access', '/api/early-access', '/pricing', '/terms', '/privacy', '/refund', '/learn', '/learn/getting-started', '/learn/credits'):
        return J(404, {'error': 'not found'})
    if p in ('/pricing', '/terms', '/privacy', '/refund', '/learn', '/learn/getting-started', '/learn/credits'): return send(200, PAGES_HTML, {'content-type': CT['.html'], 'cache-control': 'no-store'})  # v203
    if p.startswith('/f/') and method in ('GET', 'HEAD'): return await PFL.serve(sys.modules[__name__], req, p, method)  # an agent's public file (public_files.py)
    if p == '/api/mail/oauth/callback' and method == 'GET': return await TACC.oauth_callback(sys.modules[__name__], req)  # mailbox sign-in (state binds workspace + agent)
    if p == '/api/drive/oauth/callback' and method == 'GET': return await GDRV.callback(sys.modules[__name__], req)  # Google Drive sign-in (state binds the workspace)
    if p == '/api/mcp/callback' and method == 'GET': return await MCPP.callback(sys.modules[__name__], req)  # MCP server OAuth (state binds workspace + server)
    if p == '/setup' and method == 'GET': return send(200, SETUP_HTML, {'content-type': CT['.html'], 'cache-control': 'no-store', 'referrer-policy': 'no-referrer'})
    if p.startswith(('/api/setup', '/api/auth/password')):  # first-run setup, password sign-in, invite links (accounts.py): no session yet
        import accounts as ACC
        A_ = sys.modules[__name__]
        if p == '/api/setup' and method == 'GET':
            inv = await ACC.invite_info(A_, req.query_params.get('invite')) if req.query_params.get('invite') else None
            return J(200, {'needed': OWNER_EMAIL is None, 'invite': inv, 'edition': 'self' if SELF_HOSTED else 'cloud'})
        o = await jbody(req) or {}; o = o if isinstance(o, dict) else {}
        if p == '/api/setup' and method == 'POST': code, body, em = await ACC.complete_setup(A_, o, ip)
        elif p == '/api/auth/password' and method == 'POST' and PASSWORD_LOGIN: code, body, em = await ACC.sign_in(A_, o, ip)
        elif p == '/api/auth/password/set' and method == 'POST' and PASSWORD_LOGIN: code, body, em = await ACC.redeem(A_, o, ip)
        else: return J(404, {'error': 'not found'})
        if em and not await user_tenants(em): code, body, em = 403, {'error': f'no workspace access for {em}; ask a workspace owner to invite you'}, None
        if not em: return J(code, body)
        await MEM.update_many({'email': em, 'status': 'invited'}, {'$set': {'status': 'active', 'joined': now_ms()}})
        return send(code, dumps(body), {'content-type': 'application/json', 'set-cookie': session_cookie(em)})
    if OWNER_EMAIL is None and not p.startswith(('/brand/', '/assets/', '/favicon', '/apple-touch-icon', '/site.webmanifest', '/api/auth/config')):
        return J(503, {'error': 'Palverse is not set up yet: open /setup', 'setup': True}) if p.startswith('/api/') else send(302, b'', {'location': '/setup', 'cache-control': 'no-store'})
    if p == '/login': return send(200, LOGIN, {'content-type': CT['.html'], 'cache-control': 'no-store'})
    ck = req.headers.get('cookie', ''); email = valid(ck)
    TS = await user_tenants(email) if email else []
    if SELF_HOSTED: TS = [t for t in TS if t['id'] != ADMIN_T] or TS  # one workspace: the platform console is not shown (an older install has one)
    if not email or not TS:
        r = J(401, {'error': 'login required'}) if p.startswith('/api/') else send(302, b'', {'location': '/login', 'cache-control': 'no-store'})
        if email: r.headers['set-cookie'] = 'pv_s=' + COOKIE.format(0)
        return r
    want = cookie_val(ck, 'pv_t'); cur = next((t for t in TS if t['id'] == want), None) or next((t for t in TS if t['id'] != ADMIN_T), TS[0]); T, role = cur['id'], cur['role']  # no choice yet: a real workspace before the platform console
    if (cur.get('suspended') and email != OWNER_EMAIL and p.startswith('/api/')
            and p not in ('/api/me', '/api/tenant', '/api/logout')):  # console: a paused workspace can only switch away or log out
        return J(403, {'error': 'This workspace is paused by Palverse. Contact Palverse to restore it.', 'suspended': True})
    if method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        org = req.headers.get('origin')
        if org and org not in ORIGINS: return J(403, {'error': 'cross-site request refused'})
    if p.startswith('/api/onboarding'):  # Getting started checklist (onboarding.py)
        import onboarding as ONB
        r = await ONB.api(sys.modules[__name__], req, p, method, email, T, role)
        if r is not None: return r
    if p == '/api/me/password' and method == 'PUT' and PASSWORD_LOGIN:  # set or change your own password (accounts.py)
        import accounts as ACC
        o = await jbody(req) or {}; code, body = await ACC.change_password(sys.modules[__name__], email, o if isinstance(o, dict) else {}); return J(code, body)
    if p == '/api/me/profile' and method == 'PUT':  # v148: display name per workspace (memberships.name)
        o = await jbody(req) or {}; nm = re.sub(r'\s+', ' ', CTRL.sub('', str((o if isinstance(o, dict) else {}).get('name') or ''))).strip()
        if not 1 <= len(nm) <= 40: return J(400, {'error': 'name must be 1-40 characters'})
        r = await MEM.update_one({'tenant_id': T, 'email': email}, {'$set': {'name': nm, 'updated': now_ms()}})
        if not r.matched_count: return J(404, {'error': 'not a member of this workspace'})
        return J(200, {'ok': True, 'name': nm})
    if p == '/api/me':
        mm = await MEM.find_one({'tenant_id': T, 'email': email}) or {}
        return J(200, {'email': email, 'name': mm.get('name') or '', 'actor': actor_of(('owner', email, T)), 'tenant': cur, 'tenants': TS, 'platform_owner': email == OWNER_EMAIL, 'admin_tenant': ADMIN_T, 'edition': 'self' if SELF_HOSTED else 'cloud',
                       'hired': {},
                       'plan': ((await plan_of(T))[0] or {}).get('id')})  # v229: None = no plan limits (our own workspaces); 'free' locks Departments and Members
    if p == '/api/tenant/settings' and method == 'POST':  # v62: onboarding wizard (tenant owner)
        if role not in ('owner', 'admin'): return J(403, {'error': 'workspace owner/admin only'})
        o = await jbody(req) or {}; o = o if isinstance(o, dict) else {}
        THW = {'cozy': 'room', 'modern': 'office', 'executive': 'office', 'cyber': 'office', 'zen': 'room', 'beach': 'resort'}  # v85: 6 styles -> base layout
        th, st, ws = o.get('theme'), o.get('style'), o.get('ws')
        if 'name' in o and th is None and st is None and ws is None:  # the workspace's name (shown on the room's sign, the menus)
            nm = re.sub(r'\s+', ' ', _s(o.get('name'), 60)).strip()
            if not nm: return J(400, {'error': 'enter a name (up to 60 characters)'})
            await TEN.update_one({'id': T}, {'$set': {'name': nm, 'renamed_by': email, 'renamed_at': now_ms()}})
            broadcast('activity', await activity(T, True), T)
            return J(200, {'ok': True, 'name': nm})
        if 'metrics' in o and th is None and st is None and ws is None:  # v94: metrics bar config (pack, order, hidden, targets) for the workspace
            mc = o['metrics']
            if not isinstance(mc, dict) or len(dumps(mc)) > 6000: return J(400, {'error': 'metrics must be an object (max 6 KB)'})
            await TEN.update_one({'id': T}, {'$set': {'settings.metrics': mc, 'settings.updated': now_ms()}}); return J(200, {'ok': True})
        if SELF_HOSTED and (th is not None or st is not None or ws is not None): return J(404, {'error': 'the workspace style is fixed in this edition'})
        if th is None and ws is not None: th = {'resort': 'beach', 'office': 'modern', 'room': 'cozy'}.get(ws, '?')
        if (th is None and st is None) or (th is not None and th not in THW) or (st is not None and st not in ('cartoon', 'realistic')): return J(400, {'error': 'theme cozy|modern|executive|cyber|zen|beach, style cartoon|realistic'})
        sv = {'settings.updated': now_ms()}
        if th: sv['settings.theme'] = th; sv['settings.ws'] = THW[th]
        if st: sv['settings.style'] = st
        await TEN.update_one({'id': T}, {'$set': sv, '$unset': {'onboarding_pending': ''}} if role == 'owner' else {'$set': sv}); return J(200, {'ok': True, 'theme': th, 'ws': THW.get(th), 'style': st})
    if p == '/api/tenant' and method == 'POST':
        o = await jbody(req) or {}; t = next((x for x in TS if x['id'] == o.get('tenant')), None)
        if not t: return J(403, {'error': 'not a member of that tenant'})
        return send(200, dumps({'ok': True, 'tenant': t}), {'content-type': 'application/json', 'set-cookie': 'pv_t=' + t['id'] + COOKIE.format(TTL // 1000)})
    if p.startswith('/api/members'):
        r = await members_api(req, p, method, email, T, role)
        if r is not None: return r
    who = ('owner', email, T)
    if p == '/api/mail' or p.startswith('/api/mail/'): return await mail_api(req, p, method, T, ('owner', email, role))
    if p == '/api/channels' or p.startswith('/api/channels/'):  # v212: personal-account channels only in our own workspaces
        if email != OWNER_EMAIL and not await plan_exempt(T): return J(404, {'error': 'not available'})
        return await ch_api(req, p, method, T, ('owner', email, role))
    if p == SWR.BASE or p.startswith(SWR.BASE + '/'): return await SWR.api(sys.modules[__name__], req, p, method, email, T, role)  # staff wiring (channel + brain)
    if p == '/api/ra' or p.startswith('/api/ra/'): return await RAG.api(sys.modules[__name__], req, p, method, email, T, role)  # Remote Agents (platform owner)
    if p == '/api/system' or p.startswith('/api/system/'): return await RAG.system_api(sys.modules[__name__], req, p, method, email, T, role)  # the menu's System status
    if p == '/api/sessions' or p.startswith('/api/sessions/'): return await RAG.ws_api(sys.modules[__name__], req, p, method, email, T, role)  # Agents → Sessions (this workspace)
    if p == '/api/agentchat' or p.startswith('/api/agentchat/'):  # Agents → Chat (app_chat.py)
        import app_chat as APC
        return await APC.api(sys.modules[__name__], req, p, method, email, T, role)
    if p == '/api/departments':
        if method == 'GET':
            tenant = await TEN.find_one({'id': T}) or {}
            departments = [{**d, 'staff': [bid for bid in d.get('staff', []) if bid in tids(T)]} for d in tenant.get('departments') or []]
            return J(200, {'departments': departments, 'staff': [{'id': b['id'], 'name': b['name']} for b in tbots(T)]})
        if method == 'PUT':
            if role not in ('owner', 'admin') and email != OWNER_EMAIL: return J(403, {'error': 'workspace owner/admin only'})
            if ((await plan_of(T))[0] or {}).get('id') == 'free': return J_up(402, 'Departments are part of the paid plans. Upgrade to group your AI staff into departments.', limit='departments')  # v229
            o = await jbody(req) or {}
            try: departments = validate_departments(o.get('departments') if isinstance(o, dict) else None, tids(T))
            except ValueError as e: return J(400, {'error': str(e)})
            await TEN.update_one({'id': T}, {'$set': {'departments': departments}})
            broadcast('activity', await activity(T, True), T)
            return J(200, {'departments': departments})
    if p == '/api/tenant/reset' and method == 'POST':
        o = await jbody(req) or {}; o = o if isinstance(o, dict) else {}
        return await reset_workspace(T, role, email, o.get('confirm'), o.get('brains') is True)
    if p == '/api/tenant/reset' and method == 'GET': return await reset_preview(T, role, email)
    if p == '/api/staff' and method == 'POST':
        o = await jbody(req) or {}; o = o if isinstance(o, dict) else {}
        return await create_custom_agent(T, role, email, o.get('name'), o.get('model') or 'm1')
    if p.startswith('/api/staff/') and method == 'DELETE' and p.count('/') == 3:
        return await fire_custom_agent(T, role, email, unquote(p.split('/')[3]))
    if p.startswith('/api/staff/') and p.endswith('/impact') and method == 'GET' and p.count('/') == 4:
        return await staff_impact(T, role, email, unquote(p.split('/')[3]))
    if p.startswith('/api/staff/') and method == 'PATCH' and p.count('/') == 3:
        o = await jbody(req) or {}; o = o if isinstance(o, dict) else {}
        return await rename_staff(T, role, email, unquote(p.split('/')[3]), o)
    if p.startswith('/api/admin/'):
        if email != OWNER_EMAIL: return J(403, {'error': 'owner only'})
        if p.startswith('/api/admin/tenants'):  # platform console (Palverse master workspace)
            r = await TADM.api(sys.modules[__name__], req, p, method, email)
            if r is not None: return r
        if p == '/api/admin/settings':  # platform console → System Settings (max brains a workspace may have)
            import system_settings as SS
            r = await SS.api(sys.modules[__name__], req, p, method, email)
            if r is not None: return r
        r = await admin_api(req, p, method, email, T, TS)
        if r is not None: return r
    if p in ('/api/chat', '/api/botmgr') or p.startswith('/api/chat/') or p.startswith('/api/botmgr/'):
        r = await chat_api(req, p, method, who, role)
        if r is not None: return r
    if p == '/api/media': return await media_api(req, p, method, who)
    if p.startswith('/api/issues') or p.startswith('/api/versions'):
        r = await issues_api_told(req, p, method, who, role)
        if r is not None: return r
    if p.startswith('/api/bots') or p == '/api/models/assign':
        r = await bots_api(req, p, method, who)
        if r is not None: return r
    if p == '/api/models':
        try:
            models = await MD.find({}, {'_id': 0}).to_list(None); a = await MA.find({}, {'_id': 0}).to_list(None)
            return J(200, {'models': models, 'assign': {x['staff']: x['model'] for x in a}})
        except Exception: return J(503, {'error': 'db unavailable'})
    if p == '/api/activity':
        try: return J(200, await activity(T))
        except Exception: return J(503, {'error': 'db unavailable'})
    if p in ('/api/metrics/key', '/api/metrics/key/rotate'):  # v153: owner/admin only
        if role not in ('owner', 'admin'): return J(403, {'error': 'workspace owner/admin only'})
        if T == ADMIN_T: return J(404, {'error': 'metrics key not available for this workspace'})
        if p == '/api/metrics/key' and method == 'GET': k = await mkey_get(T)
        elif p == '/api/metrics/key/rotate' and method == 'POST': k = await mkey_get(T, True)
        else: return J(405, {'error': 'method not allowed'})
        return J(200, {'key': k}) if k else J(503, {'error': 'key store unavailable'})
    if p.startswith('/api/metrics/') and method == 'DELETE':  # v153: remove a metric (all points)
        if role not in ('owner', 'admin'): return J(403, {'error': 'workspace owner/admin only'})
        mid = p[len('/api/metrics/'):]
        if not MET_ID.match(mid): return J(400, {'error': 'bad metric_id'})
        r = await db.metric_points.delete_many({'tenant_id': T, 'metric_id': mid})
        broadcast('metrics', {'ts': now_ms()}, T)
        return J(200, {'ok': True, 'deleted': r.deleted_count})
    if p == '/api/metrics' and T != DEF_T:
        e = {'value': None, 'change': None, 'tracked': False}
        return J(200, {'period_days': None, 'fetched': None, 'happiness': e, 'active_users': e, 'creations': e, 'bugs': e, 'success': e, 'cost': e, 'pushed': await metrics_latest(T)})
    if p == '/api/metrics':
        try: pushed = await metrics_latest(T)
        except Exception: pushed = {}
        try:
            with open(os.environ.get('PV_METRICS_FILE') or f'{SEC}/metrics.json') as fh: m = json.load(fh)  # written by an outside metrics job
            def pick(k, vk='value'):
                x = m.get(k) or {}; v = x.get(vk)
                return {'value': v if x.get('tracked') else None, 'change': x.get('change') if x.get('tracked') else None, 'tracked': bool(x.get('tracked'))}
            c = m.get('creations') or {}; cost = m.get('cost') or {}
            out = {'period_days': m.get('period_days'), 'fetched': m.get('fetched'),
                   'happiness': pick('happiness', 'value_percent'), 'active_users': pick('active_users'),
                   'creations': {**pick('creations'), 'engines': c.get('engines'), 'artifacts': c.get('artifacts'), 'spaces': c.get('spaces')},
                   'bugs': {**pick('bugs'), 'critical': (m.get('bugs') or {}).get('critical')},
                   'success': pick('success', 'value_percent'),
                   'cost': {'value': cost.get('value_usd') if cost.get('tracked') else None, 'change': None, 'tracked': bool(cost.get('tracked')), 'month': cost.get('month')}, 'pushed': pushed}
            return J(200, out)
        except Exception: return J(200, {'period_days': None, 'error': 'builtin metrics unavailable', 'pushed': pushed})
    if p == '/api/stream':
        q: asyncio.Queue = asyncio.Queue()
        async def gen():
            clients[q] = T; viewers[q] = (T, email); asyncio.create_task(push_presence(T))
            try:
                yield 'retry: 5000\n\n'
                try: yield f'event: activity\ndata: {dumps(await activity(T))}\n\n'
                except Exception: pass
                while True:
                    if await req.is_disconnected(): break
                    try: yield await asyncio.wait_for(q.get(), 15)
                    except asyncio.TimeoutError: pass
            finally:
                clients.pop(q, None)
                if viewers.pop(q, None): asyncio.create_task(push_presence(T))
        return StreamingResponse(gen(), headers={'content-type': 'text/event-stream', 'cache-control': 'no-store', 'x-accel-buffering': 'no', 'x-content-type-options': 'nosniff'})
    raw = req.scope.get('raw_path', p.encode()).decode('latin-1').split('?')[0]
    try: rel = 'index.html' if raw == '/' else unquote(raw, errors='strict')
    except Exception: return send(404, 'not found')
    f = posixpath.normpath(ROOT + '/' + rel)
    if not f.startswith(ROOT + '/'): return send(403, 'forbidden')
    try:
        with open(f, 'rb') as fh: data = fh.read()
    except Exception: return send(404, 'not found')
    return send(200, data, {'content-type': CT.get(posixpath.splitext(f)[1], 'application/octet-stream'), 'cache-control': 'private, no-cache'})
