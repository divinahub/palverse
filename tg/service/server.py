# palverse-tg (v120: + one-shot POST /sessions/<k>/backfill; v117: + polling fallback, cursors per chat, no history import): READ-ONLY Telegram personal-account reader for Palverse Channels. Telethon (MTProto user session, like
# Telegram Web/Desktop), no browser, no bot. Rules: this file never sends messages, reactions, read receipts or online status.
# Only groups and channels (never private chats). Only followed chats are pushed to palverse; nothing is imported from history.
# Never logs phone numbers, codes, 2FA passwords, session data or message text. API keys arrive from palverse (POST /keys), memory only.
import asyncio, hmac, io, json, os, re, shutil, time, logging
from aiohttp import web, ClientSession, ClientTimeout
import segno
from telethon import TelegramClient, events, errors
from telethon.tl.types import Channel, Chat

os.umask(0o077)
PORT, SESS = 8794, os.environ.get('TG_SESSIONS', '/sessions')
PV = os.environ.get('PV_URL', 'http://palverse-web:80').rstrip('/')
MAX = int(os.environ.get('TG_MAX_SESSIONS', '5'))
TOKEN = open(os.environ.get('TG_TOKEN_FILE', '/secrets/token.txt')).read().strip()
logging.basicConfig(level=logging.WARNING); log = logging.getLogger('tg'); log.setLevel(logging.INFO)
logging.getLogger('telethon').setLevel(logging.ERROR)
KEYS = {}; S = {}; BUF = []; T0 = time.time()
ok_key = lambda k: bool(re.fullmatch(r'[A-Za-z0-9_-]{1,120}', k or ''))
dir_of = lambda k: os.path.join(SESS, k)
now = lambda: int(time.time() * 1000)

def mask(ph):
    d = re.sub(r'\D', '', str(ph or '')); return f'+{d[:2]} ••• ••• {d[-3:]}' if len(d) >= 6 else None

class Sess:
    def __init__(s, key, tenant, staff):
        s.key, s.tenant, s.staff = key, tenant, staff; s.status = 'starting'; s.client = None; s.qr = None; s.qr_at = None
        s.phone = None; s.follow = set(); s.chats = {}; s.last_sync = None; s.error = None; s.task = None; s.hash = None; s.ph = None
        s.cur = {}; s.seen = set(); s.seen_q = []; s.poll_at = None; s.polling = False; s.flood_until = 0
    def pub(s):
        o = {'status': s.status, 'phone': s.phone, 'last_sync': s.last_sync, 'error': s.error, 'followed': len(s.follow), 'cursors': sum(1 for c in s.follow if c in s.cur), 'last_poll': s.poll_at}
        if s.status == 'qr' and s.qr: o['qr'] = s.qr; o['qr_at'] = s.qr_at
        return o
    def meta_path(s): return os.path.join(dir_of(s.key), 'palverse-meta.json')
    def save(s):
        try:
            with open(s.meta_path(), 'w') as f: json.dump({'tenant': s.tenant, 'staff': s.staff, 'phone': s.phone, 'follow': sorted(s.follow), 'last_sync': s.last_sync, 'cursors': {k: v for k, v in s.cur.items() if k in s.follow}}, f)
        except Exception: pass

def mk_client(s):
    os.makedirs(dir_of(s.key), mode=0o700, exist_ok=True)
    c = TelegramClient(os.path.join(dir_of(s.key), 'tg'), KEYS['id'], KEYS['hash'], device_model='Palverse reader', system_version='Linux', app_version='1.0',
                       lang_code='en', system_lang_code='en', receive_updates=True, request_retries=3, connection_retries=3, auto_reconnect=True)
    c.add_event_handler(lambda e: on_msg(s, e), events.NewMessage(incoming=True, outgoing=True))
    return c

def kind_of(ent):
    if isinstance(ent, Chat): return 'group'
    if isinstance(ent, Channel): return 'channel' if ent.broadcast else 'group'
    return None

def mark_seen(s, cid, mid):
    k = (cid, mid)
    if k in s.seen: return False
    s.seen.add(k); s.seen_q.append(k)
    if len(s.seen_q) > 5000: s.seen.discard(s.seen_q.pop(0))
    return True

def push(s, cid, m):
    if not mark_seen(s, cid, m.id): return  # dedupe event handler vs poller
    text = (m.message or '')[:8000]; media = None
    if m.media: media = type(m.media).__name__.replace('MessageMedia', '').lower()[:20] or 'media'
    if not text and not media: return
    snd = m.sender if m.sender else None; name = None
    if snd is not None: name = getattr(snd, 'title', None) or ' '.join(x for x in [getattr(snd, 'first_name', None), getattr(snd, 'last_name', None)] if x) or None
    c = s.chats.get(cid) or {}; c['last_at'] = now(); s.chats[cid] = c
    if len(BUF) >= 5000: return  # memory cap
    BUF.append({'tenant': s.tenant, 'staff': s.staff, 'provider': 'telegram', 'chat': cid, 'chat_name': c.get('name'), 'kind': c.get('kind'),
                'id': str(m.id), 'sender': name, 'sender_id': str(m.sender_id) if m.sender_id else None, 'from_me': bool(m.out),
                'ts': int(m.date.timestamp() * 1000) if m.date else now(), 'text': text, 'media': media})

async def on_msg(s, e):
    try:
        cid = f'tg:{e.chat_id}'
        if e.is_private or cid not in s.follow: return  # groups/channels only, followed only
        push(s, cid, e.message)
    except Exception as x: log.warning('msg handler error %s', type(x).__name__)

async def poll(s):
    """Fallback for chats whose live updates Telegram doesn't push. Read-only: get_messages only, never marks read."""
    if s.polling or s.status != 'connected' or time.time() < s.flood_until: return
    s.polling = True; got = 0; init = 0
    try:
        for cid in sorted(s.follow):
            if cid in s.chats and s.chats[cid].get('kind') not in ('group', 'channel'): continue
            try: peer = int(cid[3:])
            except Exception: continue
            try:
                if cid not in s.cur:  # first sight: start at the latest message, no history import
                    ms = await s.client.get_messages(peer, limit=1)
                    s.cur[cid] = ms[0].id if ms else 0; init += 1
                    for m in ms: mark_seen(s, cid, m.id)
                    continue
                ms = await s.client.get_messages(peer, min_id=s.cur[cid], limit=50)
                for m in sorted(ms, key=lambda m: m.id):
                    if m.id > s.cur[cid]: s.cur[cid] = m.id
                    push(s, cid, m); got += 1
            except errors.FloodWaitError as x:
                s.flood_until = time.time() + x.seconds + 5; log.warning('poll %s flood wait %d s', s.key, x.seconds); break
            except Exception as x: log.warning('poll %s chat failed %s', s.key, type(x).__name__)
            await asyncio.sleep(1)
        s.poll_at = now(); s.save()
        if got or init: log.info('poll %s: %d new, %d cursors initialised', s.key, got, init)
    finally: s.polling = False

async def backfill(s, hours, limit):
    """v120: one-shot, owner-approved import of recent messages from followed chats. Read-only; cursors only move forward; ingest dedupes by id."""
    if s.status != 'connected': return {'error': 'not connected'}
    cut = time.time() - hours * 3600; out = {'group': 0, 'channel': 0, 'chats': 0, 'failed': 0}
    for cid in sorted(s.follow):
        try:
            peer = int(cid[3:]); ms = await s.client.get_messages(peer, limit=limit); k = (s.chats.get(cid) or {}).get('kind') or 'group'
            ms = [m for m in ms if m.date and m.date.timestamp() >= cut]; before = len(BUF)
            for m in sorted(ms, key=lambda m: m.id):
                s.seen.discard((cid, m.id)); push(s, cid, m)
                if m.id > s.cur.get(cid, 0): s.cur[cid] = m.id
            out[k if k in out else 'group'] += len(BUF) - before; out['chats'] += 1
        except errors.FloodWaitError as x: s.flood_until = time.time() + x.seconds + 5; out['flood_wait_s'] = x.seconds; break
        except Exception: out['failed'] += 1
        await asyncio.sleep(1)
    s.save(); log.info('backfill %s: %d group + %d channel msgs from %d chats', s.key, out['group'], out['channel'], out['chats'])
    return out

async def sync_chats(s):
    out = {}
    async for d in s.client.iter_dialogs(limit=500):
        k = kind_of(d.entity)
        if not k: continue
        out[f'tg:{d.id}'] = {'name': (d.name or '')[:200], 'kind': k, 'members': getattr(d.entity, 'participants_count', None), 'last_at': int(d.date.timestamp() * 1000) if d.date else None}
    s.chats = out; s.last_sync = now(); s.save()

async def became_connected(s):
    me = await s.client.get_me(); s.phone = mask(getattr(me, 'phone', None)); s.status = 'connected'; s.error = None; s.qr = None; s.hash = None; s.ph = None
    s.save(); log.info('session %s connected', s.key)
    try: await sync_chats(s)
    except Exception as x: log.warning('sync %s failed %s', s.key, type(x).__name__)

def qr_svg(url):
    b = io.BytesIO(); segno.make(url, error='m').save(b, kind='svg', scale=5, border=2, xmldecl=False); return b.getvalue().decode()

async def qr_loop(s):
    try:
        ql = await s.client.qr_login()
        for _ in range(10):  # ~5 minutes of rotating QR codes
            s.qr = qr_svg(ql.url); s.qr_at = now(); s.status = 'qr'
            try: await ql.wait(timeout=30); return await became_connected(s)
            except asyncio.TimeoutError: await ql.recreate()
            except errors.SessionPasswordNeededError: s.status = 'password'; s.qr = None; return
        s.status = 'expired'; s.error = 'QR expired - press Connect again'; s.qr = None
    except asyncio.CancelledError: raise
    except Exception as x: s.status = 'error'; s.error = f'QR login failed ({type(x).__name__})'; log.warning('qr %s %s', s.key, type(x).__name__)

async def stop(key, logout):
    s = S.pop(key, None)
    if s:
        if s.task: s.task.cancel()
        try:
            if logout and s.client and await s.client.is_user_authorized(): await s.client.log_out()
        except Exception: pass
        try:
            if s.client: await s.client.disconnect()
        except Exception: pass
    if logout or not (s and s.status == 'connected'): shutil.rmtree(dir_of(key), ignore_errors=True)  # never leave half-logins behind

async def start(key, tenant, staff):
    if key in S and S[key].status == 'connected': return S[key]
    await stop(key, False)
    if len(S) >= MAX: raise web.HTTPConflict(text=json.dumps({'error': f'max {MAX} Telegram sessions'}), content_type='application/json')
    s = Sess(key, tenant, staff); S[key] = s; s.client = mk_client(s)
    try: await asyncio.wait_for(s.client.connect(), 25)
    except Exception: await stop(key, False); raise web.HTTPServiceUnavailable(text=json.dumps({'error': 'cannot reach Telegram right now - try again'}), content_type='application/json')
    s.save(); return s

async def resume_all():
    if not KEYS or not os.path.isdir(SESS): return
    for k in os.listdir(SESS):
        if k in S or not ok_key(k): continue
        try:
            m = json.load(open(os.path.join(dir_of(k), 'palverse-meta.json')))
            s = Sess(k, m['tenant'], m['staff']); s.follow = set(m.get('follow') or []); s.phone = m.get('phone'); s.last_sync = m.get('last_sync'); s.cur = {k: int(v) for k, v in (m.get('cursors') or {}).items()}
            s.client = mk_client(s); await s.client.connect()
            if await s.client.is_user_authorized(): S[k] = s; await became_connected(s)
            else: await s.client.disconnect(); s.status = 'logged_out'; s.error = 'Telegram ended this login - connect again'; S[k] = s
        except Exception as x: log.warning('resume %s failed %s', k, type(x).__name__)

async def flush():
    global BUF
    if not BUF: return
    items, BUF = BUF[:500], BUF[500:]
    try:
        async with ClientSession(timeout=ClientTimeout(total=20)) as h:
            async with h.post(PV + '/api/channels/_ingest', json={'items': items}, headers={'authorization': 'Bearer ' + TOKEN}) as r:
                if r.status != 200: raise RuntimeError(r.status)
    except Exception as x:
        log.warning('push failed %s (%d queued)', x, len(items)); BUF = (items + BUF)[:5000]

async def bg():
    n = 0
    while True:
        await asyncio.sleep(30); n += 1
        await flush()
        if n % 4 == 0:
            for s in list(S.values()):
                if s.status == 'connected': asyncio.create_task(poll(s))
        if n % 30 == 0:
            for s in list(S.values()):
                if s.status == 'connected':
                    try: await sync_chats(s)
                    except Exception: pass

def J(c, o): return web.json_response(o, status=c)
async def body(r):
    try: return await r.json()
    except Exception: return {}

@web.middleware
async def auth(req, handler):
    if req.path != '/health' and not hmac.compare_digest(req.headers.get('authorization', ''), 'Bearer ' + TOKEN): return J(401, {'error': 'invalid token'})
    try: return await handler(req)
    except web.HTTPException: raise
    except errors.FloodWaitError as x: return J(429, {'error': f'Telegram asks to wait {x.seconds} s before trying again'})
    except errors.RPCError as x: return J(400, {'error': f'Telegram: {x.__class__.__name__.replace("Error", "")}'})
    except Exception as x: log.warning('handler %s %s', req.path, type(x).__name__); return J(500, {'error': 'Telegram service error'})

async def health(r): return J(200, {'ok': True, 'keys': bool(KEYS), 'sessions': len(S), 'connected': sum(s.status == 'connected' for s in S.values()), 'max': MAX, 'uptime_s': int(time.time() - T0), 'queued': len(BUF)})
async def keys(r):
    b = await body(r)
    try: i, hsh = int(b.get('api_id')), str(b.get('api_hash') or '')
    except Exception: return J(400, {'error': 'bad keys'})
    if not re.fullmatch(r'[0-9a-f]{32}', hsh) or i <= 0: return J(400, {'error': 'bad keys'})
    fresh = not KEYS; KEYS.update({'id': i, 'hash': hsh})
    if fresh: asyncio.create_task(resume_all())
    return J(200, {'keys': True})
def need_keys():
    if not KEYS: raise web.HTTPServiceUnavailable(text=json.dumps({'error': 'Telegram API keys not set', 'keys': False}), content_type='application/json')
async def sessions(r):
    t = r.query.get('tenant'); return J(200, {'keys': bool(KEYS), 'sessions': [{'staff': s.staff, **s.pub()} for s in S.values() if not t or s.tenant == t]})
async def sess(r):
    k = r.match_info['k']; rest = r.match_info.get('rest') or ''; m = r.method
    if not ok_key(k): return J(404, {'error': 'bad key'})
    s = S.get(k)
    if rest == 'status' and m == 'GET': return J(200, {**(s.pub() if s else {'status': 'disconnected'}), 'keys': bool(KEYS)})
    if rest == '' and m == 'DELETE': await stop(k, True); return J(200, {'status': 'disconnected'})
    if rest == 'cancel' and m == 'POST':
        if s and s.status == 'connected': return J(409, {'error': 'connected; use DELETE to disconnect'})
        await stop(k, False); return J(200, {'status': 'disconnected'})
    if rest == 'follow' and m == 'PUT':
        if not s: return J(409, {'error': 'not connected'})
        b = await body(r); s.follow = {x for x in (b.get('ids') or []) if re.fullmatch(r'tg:-?\d{1,20}', str(x))}; s.save(); asyncio.create_task(poll(s)); return J(200, {'followed': len(s.follow)})
    if rest == 'chats' and m == 'GET':
        if not s or s.status != 'connected': return J(409, {'error': 'not connected'})
        if r.query.get('refresh') == '1' or not s.chats: await sync_chats(s)
        if r.query.get('refresh') == '1': asyncio.create_task(poll(s))
        return J(200, {'last_sync': s.last_sync, 'chats': [{'id': i, **c} for i, c in s.chats.items()]})
    if rest == 'sync' and m == 'POST':
        if not s or s.status != 'connected': return J(409, {'error': 'not connected'})
        await poll(s); await flush(); return J(200, s.pub())
    if rest == 'backfill' and m == 'POST':  # v120: one-shot, token-guarded, max 48 h / 50 per chat
        if not s or s.status != 'connected': return J(409, {'error': 'not connected'})
        try: h, lim = min(48, max(1, int(r.query.get('hours', 24)))), min(50, max(1, int(r.query.get('limit', 20))))
        except Exception: return J(400, {'error': 'bad hours/limit'})
        o = await backfill(s, h, lim)
        for _ in range(20):
            n0 = len(BUF)
            if not n0: break
            await flush()
            if len(BUF) >= n0: o['queued'] = len(BUF); break
        return J(200, o)
    need_keys(); b = await body(r)
    if rest == 'qr' and m == 'POST':
        s = await start(k, str(b.get('tenant')), str(b.get('staff')))
        if s.status == 'connected': return J(200, s.pub())
        s.task = asyncio.create_task(qr_loop(s))
        for _ in range(30):
            if s.status != 'starting': break
            await asyncio.sleep(0.5)
        return J(200, s.pub())
    if rest == 'phone' and m == 'POST':
        ph = re.sub(r'[^\d]', '', str(b.get('phone') or ''))
        if not re.fullmatch(r'[1-9]\d{7,14}', ph): return J(400, {'error': 'enter the phone number with country code'})
        s = await start(k, str(b.get('tenant')), str(b.get('staff')))
        if s.status == 'connected': return J(200, s.pub())
        sent = await s.client.send_code_request('+' + ph); s.ph = '+' + ph; s.hash = sent.phone_code_hash; s.status = 'code'; return J(200, s.pub())
    if rest == 'code' and m == 'POST':
        if not s or s.status != 'code': return J(409, {'error': 'request a code first'})
        code = re.sub(r'\D', '', str(b.get('code') or ''))
        if not 4 <= len(code) <= 8: return J(400, {'error': 'enter the code from the Telegram app'})
        try: await s.client.sign_in(phone=s.ph, code=code, phone_code_hash=s.hash)
        except errors.SessionPasswordNeededError: s.status = 'password'; return J(200, s.pub())
        except (errors.PhoneCodeInvalidError,): return J(400, {'error': 'wrong code - try again'})
        except errors.PhoneCodeExpiredError: await stop(k, False); return J(400, {'error': 'code expired - start again'})
        await became_connected(s); return J(200, s.pub())
    if rest == 'password' and m == 'POST':
        if not s or s.status != 'password': return J(409, {'error': 'no password step pending'})
        pw = str(b.get('password') or ''); b = None
        if not pw: return J(400, {'error': 'enter the 2FA password'})
        try: await s.client.sign_in(password=pw)
        except errors.PasswordHashInvalidError: return J(400, {'error': 'wrong 2FA password'})
        finally: pw = None
        await became_connected(s); return J(200, s.pub())
    return J(405, {'error': 'method not allowed'})

async def main():
    os.makedirs(SESS, exist_ok=True)
    app = web.Application(middlewares=[auth], client_max_size=1 << 20)
    app.router.add_get('/health', health); app.router.add_post('/keys', keys); app.router.add_get('/sessions', sessions)
    app.router.add_route('*', '/sessions/{k}', sess); app.router.add_route('*', '/sessions/{k}/{rest}', sess)
    run = web.AppRunner(app, access_log=None); await run.setup(); await web.TCPSite(run, '0.0.0.0', PORT).start()
    log.info('palverse-tg listening on %d', PORT); asyncio.create_task(bg())
    await asyncio.Event().wait()

if __name__ == '__main__': asyncio.run(main())
