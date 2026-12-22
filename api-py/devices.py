"""Computers: a person's own Mac (later Windows) that agents may use, with the person's permission (docs/desktop-agent.md).
Set 2026-12-10.

The computer runs the Palverse desktop agent (site/assets/palverse_agent.py, standard library only). It is paired once with a code
from Agent Settings → 💻 Computers and then asks Palverse for work over HTTPS (long polling; nothing listens on the computer).
An agent (skill desktop, scope 'desktop') queues an action for a computer it is allowed to use; the computer shows the person a
dialog (Allow / Deny) unless they chose otherwise on that computer, runs it, and posts the result; the agent waits for it.
Every action is kept for 30 days (the log in Agent Settings).
"""
import asyncio, datetime, hashlib, json, os, re, secrets, time
from urllib.parse import urlsplit

PAIR_TTL_MS = 15 * 60000
# Where computers POST job results (agent 0.7.5+): the same app, but DNS-only (not behind Cloudflare), because on some
# links uploads through Cloudflare crawl at a few KB/s and a screenshot never arrives. Agents fall back to palverse.io.
AGENT_UPLOAD = os.environ.get('PV_AGENT_UPLOAD', 'https://agent.palverse.io')
# /download/<name>: the agent for each OS (the deploy script copies them into the site's assets; desktop-agent/dist for the apps)
DOWNLOADS = {'palverse_agent.py': 'text/x-python; charset=utf-8', 'palverse-agent-linux.tar.gz': 'application/gzip',
             'palverse-agent.ps1': 'text/plain; charset=utf-8',  # Windows without the app: installs and manages the command-line agent
             'palverse-agent-mac.zip': 'application/zip', 'palverse-agent-windows-x64.exe': 'application/vnd.microsoft.portable-executable',
             'palverse-agent-windows-arm64.exe': 'application/vnd.microsoft.portable-executable',
             # {"windows-x64": {"version", "file", "sha256", "size"}, ...}: the Windows app updates itself from it (the deploy script writes it)
             'agent-latest.json': 'application/json'}


def downloads(A):
    """The app downloads this server has: {'mac': url, 'windows': url, 'windows_arm64': url, 'windows_cli': url} (missing files left out)."""
    import os
    root = getattr(A, 'ROOT', None)
    if not root: return {}
    have = {k: n for k, n in (('mac', 'palverse-agent-mac.zip'), ('windows', 'palverse-agent-windows-x64.exe'),
                              ('windows_arm64', 'palverse-agent-windows-arm64.exe'), ('windows_cli', 'palverse-agent.ps1')) if os.path.isfile(f'{root}/assets/{n}')}
    return {k: f'{A.BASE}/download/{n}' for k, n in have.items()}
JOB_DAYS = 30
POLL_S = 25                      # how long the computer's poll is held open
ONLINE_MS = 90_000               # seen within this time = online
KINDS = ('run', 'ls', 'read', 'write', 'screenshot', 'info', 'screen', 'click', 'move', 'drag', 'scroll', 'type', 'key', 'open', 'chrome_fetch')  # desktop-agent/PROTOCOL.md
SERVICES = ('desktop', 'headless', 'remote-chrome')
LOCAL_KINDS = ('local_brain', 'local_chrome')
BRAIN_ID = re.compile(r'brain_[0-9a-f]{32}')
ARG_MAX = 12 * 1024 * 1024       # a job's arguments (a file to write, base64)
RESULT_MAX = 14 * 1024 * 1024    # a job's result (a file read or a screenshot, base64)
WAIT_MAX_S = 300                 # an agent waits at most this long for one action


def now_ms(): return int(time.time() * 1000)
def utc(): return datetime.datetime.now(datetime.timezone.utc)
def devs(A): return A.db.devices
def codes(A): return A.db.device_pair_codes
def jobs(A): return A.db.device_jobs
def h(tok): return hashlib.sha256(tok.encode()).hexdigest()


async def ensure_indexes(A):
    await devs(A).create_index('id', unique=True)
    await devs(A).create_index('hash', unique=True)
    await devs(A).create_index('tenant_id')
    await devs(A).create_index([('tenant_id', 1), ('local_chrome', 1), ('created', 1)])
    await codes(A).create_index('code', unique=True)
    await codes(A).create_index('expire_at', expireAfterSeconds=0)
    await jobs(A).create_index('id', unique=True)
    await jobs(A).create_index([('device', 1), ('status', 1), ('created', 1)])
    await jobs(A).create_index([('tenant_id', 1), ('staff', 1), ('created', -1)])
    await jobs(A).create_index('expire_at', expireAfterSeconds=0)


def pub(d):
    return {'id': d['id'], 'name': d['name'], 'os': d.get('os'), 'online': (now_ms() - (d.get('last_seen') or 0)) < ONLINE_MS,
            'last_seen': d.get('last_seen'), 'agents': d.get('agents') or [], 'mode': d.get('mode'), 'paused': bool(d.get('paused')),
            'created': d.get('created'), 'by': d.get('by'), 'version': d.get('version'), 'service': d.get('service') or 'desktop', 'root': bool(d.get('root')),
            'terminal_sessions': bool(d.get('terminal_sessions')), 'desktop_session': d.get('desktop_session'), 'local_chrome': bool(d.get('local_chrome')), 'local_brains': d.get('local_brains') or [],
            'user': d.get('user'), 'ip': d.get('ip')}


def client_ip(req):  # the address the trusted proxy saw (app.client_ip: never the first X-Forwarded-For entry, which the caller can set)
    import os
    n = max(1, int(os.environ.get('PV_TRUSTED_PROXIES', '1') or 1))
    xff = [x.strip() for x in (req.headers.get('x-forwarded-for') or '').split(',') if x.strip()]
    if len(xff) >= n: return xff[-n][:64]
    c = getattr(req, 'client', None)
    return ((c.host if c else '') or (xff[0] if xff else ''))[:64]


def job_pub(j, full=False):
    out = {k: j.get(k) for k in ('id', 'device', 'staff', 'kind', 'status', 'created', 'started', 'finished', 'by', 'error')}
    out['summary'] = j.get('summary') or ''
    if full: out['result'] = j.get('result')
    return out


def summary(kind, args):
    if kind == 'run': return f"run: {str(args.get('command') or '')[:300]}"
    if kind in ('ls', 'read'): return f"{kind} {str(args.get('path') or '')[:300]}"
    if kind == 'write': return f"write {str(args.get('path') or '')[:300]} ({len(str(args.get('data') or '')) * 3 // 4} bytes)"
    xy = lambda a, x='x', y='y': f"({a.get(x)}, {a.get(y)})"
    if kind == 'click': return f"{'double-' if args.get('double') else ''}{'right-' if args.get('button') == 'right' else ''}click at {xy(args)}"
    if kind == 'move': return f'move the mouse to {xy(args)}'
    if kind == 'drag': return f"drag from {xy(args)} to {xy(args, 'x2', 'y2')}"
    if kind == 'scroll': return f"scroll {args.get('dy') or 0} lines" + (f" at {xy(args)}" if args.get('x') is not None else '')
    if kind == 'type' and args.get('secret'): return f"type the password for {str(args.get('secret_label') or 'a sign-in')[:80]}"
    if kind == 'type': t = str(args.get('text') or ''); return f'type “{t[:120]}”' + ('…' if len(t) > 120 else '')
    if kind == 'key': return f"press {str(args.get('keys') or '')[:40]}"
    if kind == 'open': return f"open {str(args.get('app') or args.get('url') or '')[:200]}"
    if kind == 'chrome_fetch': return f"Remote Chrome: {urlsplit(args['url']).hostname}"
    return kind


async def register_local(A, d, o, upd):
    """Advertise capabilities using the pairing's tenant. Accept only public instance metadata."""
    service = upd.get('service')
    if service is None:
        return
    session = o.get('desktop_session')
    upd['terminal_sessions'] = service == 'headless' and o.get('terminal_sessions') is True
    upd['rtc_video'] = service == 'desktop' and o.get('rtc_video') is True
    upd['desktop_session'] = session if service == 'desktop' and session in ('console', 'rdp', 'disconnected') else None
    upd['local_chrome'] = service == 'desktop' and o.get('local_chrome') is True
    raw = o.get('local_brains') if service == 'desktop' else None
    registrations = []
    for item in raw[:8] if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        ident, kind, name = item.get('id'), item.get('type'), item.get('name')
        if not isinstance(ident, str) or not BRAIN_ID.fullmatch(ident):
            continue
        if kind not in ('codex', 'claude_code') or not isinstance(name, str) or not name.strip():
            continue
        query = {'id': ident, 'tenant_id': d['tenant_id'], 'local_device': d['id']}
        existing = await A.db.staff_brains.find_one({'id': ident}, {'_id': 0, 'local_device': 1, 'tenant_id': 1, 'type': 1})
        if ident in registrations:
            continue
        if existing:
            if existing != {'local_device': d['id'], 'tenant_id': d['tenant_id'], 'type': kind}:
                continue
            await A.db.staff_brains.update_one(query, {'$set': {'local_active': True, 'name': name.strip()[:80]}})
        else:
            import resource_limits as RL  # Local Brains a workspace may have (System Settings): a new one past that is not registered
            try: await RL.check(A, d['tenant_id'], 'local_brains')
            except RL.LimitError: continue
            from pymongo.errors import DuplicateKeyError
            try:
                await A.db.staff_brains.insert_one(query | {'type': kind, 'name': name.strip()[:80], 'local_active': True,
                    'auth': 'login', 'model': '', 'revision': ident, 'created': now_ms()})
            except DuplicateKeyError:
                continue
        registrations.append(ident)
    upd['local_brains'] = registrations
    if set(d.get('local_brains') or []) - set(registrations):
        await A.db.staff_brains.update_many({'tenant_id': d['tenant_id'], 'local_device': d['id'],
            'id': {'$nin': registrations}}, {'$set': {'local_active': False}})


async def local_job(A, d, tenant, staff, kind, args, timeout):
    """Queue a bounded, private capability request and discard the stored payload when it finishes."""
    if d.get('paused') or now_ms() - (d.get('last_seen') or 0) >= ONLINE_MS:
        return 409, {'error': 'The paired Palverse Agent is paused or offline.'}
    ident = 'dj_' + secrets.token_hex(6)
    deadline = now_ms() + timeout * 1000
    await jobs(A).insert_one({'id': ident, 'device': d['id'], 'tenant_id': tenant, 'staff': staff,
        'kind': kind, 'args': args, 'staff_name': staff, 'summary': 'Local Brain turn' if kind == 'local_brain' else 'Local Remote Chrome',
        'status': 'queued', 'created': now_ms(), 'deadline': deadline, 'expire_at': utc() + datetime.timedelta(seconds=timeout + 60)})
    try:
        while now_ms() < deadline:
            job = await jobs(A).find_one({'id': ident}, {'_id': 0, 'status': 1, 'result': 1, 'error': 1})
            if job and job['status'] == 'done':
                return 200, job.get('result') or {}
            if not job or job['status'] in ('failed', 'denied'):
                return 409, {'error': (job or {}).get('error') or 'The local capability was unavailable.'}
            await asyncio.sleep(0.5)
        return 504, {'error': 'The paired Palverse Agent did not finish in time.'}
    finally:
        await jobs(A).delete_one({'id': ident})


async def fill_secret(A, j, payload):
    """A job that types a password from a secure link carries only its id (sec_…) in the database; the password goes into the
    payload handed to the computer now and is never stored. -> False when it can no longer be typed (the job is failed)."""
    args = payload.get('args') if isinstance(payload.get('args'), dict) else {}
    holder = args.get('body') if j.get('kind') == 'local_chrome' and isinstance(args.get('body'), dict) else args
    if not holder.get('secret'): return True
    import agent_manage as AM
    try: value, _ = await AM.secret_value(A, j['tenant_id'], j['staff'], holder['secret'])
    except AM.ManageError as e:
        await jobs(A).update_one({'id': j['id']}, {'$set': {'status': 'failed', 'error': str(e)}})
        return False
    holder = dict(holder); holder.pop('secret'); holder.pop('secret_label', None); holder['text'] = value
    payload['args'] = {**args, 'body': holder} if j.get('kind') == 'local_chrome' else holder
    return True


# ---------------------------------------------------------------- the computer (no login: its own device token)
async def device_of(A, req):
    a = req.headers.get('authorization', '')
    t = a[7:].strip() if a.startswith('Bearer ') else ''
    if not t.startswith('pvd_'): return None
    d = await devs(A).find_one({'hash': h(t)})
    if d:
        d['last_seen'] = now_ms(); upd = {'last_seen': d['last_seen']}
        ip = client_ip(req)  # every request, not only hello: an agent sends hello once at start, then only polls /next
        if ip and ip != d.get('ip'): d['ip'] = upd['ip'] = ip
        await devs(A).update_one({'id': d['id']}, {'$set': upd})
    return d


async def device_api(A, req, p, method):
    """/api/device/pair (POST {code, name, os}) · /api/device/next (GET: the next action, held up to 25 s) ·
    /api/device/jobs/<id> (POST the result) · /api/device/hello (POST {version, mode, os}: who am I)."""
    J = A.J
    if p == '/api/device/pair' and method == 'POST':
        o = await A.jbody(req, 4000) or {}
        c = await codes(A).find_one_and_delete({'code': str(o.get('code') or '').strip().upper()})
        if not c or c['expire_at'].replace(tzinfo=datetime.timezone.utc) < utc(): return J(400, {'error': 'that code is wrong or expired; make a new one in Palverse'})
        import resource_limits as RL  # codes made before the workspace reached its computers
        if (r := await RL.block(A, c['tenant_id'], 'computers')): return r
        tok = 'pvd_' + secrets.token_urlsafe(32)
        d = {'id': c.get('device') or 'dv_' + secrets.token_hex(6), 'tenant_id': c['tenant_id'], 'hash': h(tok), 'name': re.sub(r'[\x00-\x1f]', '', str(o.get('name') or 'My computer'))[:60],
             'os': str(o.get('os') or '')[:40], 'agents': c.get('agents') or [], 'created': now_ms(), 'by': c.get('by'), 'last_seen': None,
             'version': str(o.get('version') or '')[:20], 'mode': 'ask'}
        await devs(A).insert_one(dict(d))
        return J(201, {'token': tok, 'device': pub(d), 'note': 'Keep this token on this computer only.'})
    d = await device_of(A, req)
    if not d: return J(401, {'error': 'unknown or removed computer: pair it again'})
    if p == '/api/device/hello' and method in ('GET', 'POST'):
        o = (await A.jbody(req, 4000) if method == 'POST' else {}) or {}
        if not isinstance(o, dict): return J(400, {'error': 'Send a JSON object.'})
        upd = {k: str(o.get(k))[:40] for k in ('version', 'mode', 'os') if o.get(k)}
        if o.get('service') in SERVICES: upd['service'] = o['service']
        if 'root' in o: upd['root'] = o.get('root') is True
        if o.get('user'): upd['user'] = re.sub(r'[\x00-\x1f]', '', str(o['user']))[:64]
        if client_ip(req): upd['ip'] = client_ip(req)
        await register_local(A, d, o, upd)
        if upd: await devs(A).update_one({'id': d['id']}, {'$set': upd})
        return J(200, {'device': pub({**d, **upd}), **({'upload': AGENT_UPLOAD} if AGENT_UPLOAD else {})})
    if p == '/api/device/video' and method == 'POST':
        # Read-only lease check. Only the signed-in owner can extend it.
        data = await A.jbody(req, 512)
        video = data.get('id') if isinstance(data, dict) else None
        if not isinstance(video, str) or not re.fullmatch(r'dj_[0-9a-f]{12}', video):
            return J(400, {'error': 'Invalid video session.'})
        valid = await devs(A).find_one({'id': d['id'], 'hash': d['hash'], 'service': 'desktop',
            'paused': {'$ne': True}, 'rtc_video': True, 'viewer.video': video,
            'viewer.video_until': {'$gt': now_ms()}, 'viewer.until': {'$gt': now_ms()}}, {'id': 1})
        return J(200 if valid else 409, {'active': bool(valid)})
    if p == '/api/device/next' and method == 'GET':
        end = time.time() + POLL_S
        while True:
            current = await devs(A).find_one({'id': d['id']})
            if not current: return J(401, {'error': 'This computer was removed.'})
            if current.get('end_terminals'):
                await devs(A).update_one({'id': d['id']}, {'$unset': {'end_terminals': ''}})
                return J(200, {'end_terminals': True})
            if current.get('paused'):
                if time.time() >= end: return A.send(204)
                await asyncio.sleep(1)
                continue
            kinds = list(KINDS)
            if current.get('rtc_video') and (current.get('viewer') or {}).get('video'):
                kinds.append('viewer_video')
            if current.get('local_chrome'): kinds.append('local_chrome')
            if current.get('local_brains'): kinds.append('local_brain')
            j = await jobs(A).find_one_and_update({'device': d['id'], 'status': 'queued', 'kind': {'$in': kinds},
                                                  '$or': [{'deadline': {'$exists': False}}, {'deadline': {'$gt': now_ms()}}]}, {'$set': {'status': 'running', 'started': now_ms()}},
                                                  sort=[('created', 1)], projection={'_id': 0})
            if j and j.get('viewer'):
                check = {'id': d['id'], 'viewer.token': j['viewer'], 'viewer.until': {'$gt': now_ms()},
                         'paused': {'$ne': True}, 'service': {'$in': [None, 'desktop']}}
                if j['kind'] == 'viewer_video':
                    check.update({'viewer.video': j['id'], 'viewer.video_until': {'$gt': now_ms()}})
                elif j['kind'] != 'screenshot': check['viewer.control'] = True
                if not await devs(A).find_one(check):
                    await jobs(A).delete_one({'id': j['id']})
                    continue
            if j:
                payload = {k: j.get(k) for k in ('id', 'kind', 'args', 'staff_name', 'by', 'summary', 'deadline')}
                if not await fill_secret(A, j, payload): continue
                if j.get('owner') and j.get('terminal'):
                    if not current.get('terminal_sessions'):
                        await jobs(A).update_one({'id': j['id']}, {'$set': {'status': 'failed', 'error': 'Terminal unavailable. Reopen the CLI.'}})
                        continue
                    payload.update({k: j.get(k) for k in ('terminal', 'terminal_close', 'terminal_resume')})
                return J(200, {'job': payload})
            if time.time() >= end: return A.send(204)
            if (current.get('viewer') or {}).get('until', 0) > now_ms():
                await asyncio.sleep(.07)
                if now_ms() - current.get('last_seen', 0) < 1000: continue
            elif current.get('terminal_sessions'): await wait_terminal(d['id'], 1)
            else: await asyncio.sleep(1)
            await devs(A).update_one({'id': d['id']}, {'$set': {'last_seen': now_ms()}})
    m = re.fullmatch(r'/api/device/jobs/(dj_[0-9a-f]{12})', p)
    if m and method == 'POST':
        raw = b''
        async for chunk in req.stream():
            raw += chunk
            if len(raw) > RESULT_MAX: return J(413, {'error': 'result too large'})
        try: o = json.loads(raw or b'{}')
        except ValueError: return J(400, {'error': 'need JSON'})
        status = o.get('status') if o.get('status') in ('done', 'failed', 'denied') else 'failed'
        r = await jobs(A).update_one({'id': m[1], 'device': d['id'], 'status': 'running'},
                                     {'$set': {'status': status, 'finished': now_ms(), 'result': o.get('result'), 'error': str(o.get('error') or '')[:500] or None}})
        if r.modified_count: wake_terminal(m[1])
        return J(200 if r.modified_count else 404, {'ok': bool(r.modified_count)})
    return J(404, {'error': 'unknown device endpoint'})


# ---------------------------------------------------------------- the agent (skill desktop, scope 'desktop'): /api/agent/desktop[...]
async def agent_api(A, req, p, method, tok):
    """/api/agent/desktop (GET: computers this agent may use) · /jobs (POST {device, kind, args, wait}: queue it and wait) ·
    /jobs/<id> (GET: status and result). Actions only when an owner or admin asks in the chat, or an automation they set up."""
    J = A.J
    T, staff, chat = tok['tenant_id'], tok['staff'], tok.get('chat') or {}
    sub = p[len('/api/agent/desktop'):]
    if sub == '' and method == 'GET':
        return J(200, {'computers': [pub(d) async for d in devs(A).find({'tenant_id': T, 'agents': staff})]})
    m = re.fullmatch(r'/jobs/(dj_[0-9a-f]{12})', sub)
    if m and method == 'GET':
        j = await jobs(A).find_one({'id': m[1], 'tenant_id': T, 'staff': staff}, {'_id': 0})
        return J(200, {'job': job_pub(j, True)}) if j else J(404, {'error': 'no such action'})
    if sub == '/jobs' and method == 'POST':
        if chat.get('role') not in ('owner', 'admin', 'automation'):
            return J(403, {'error': 'only the workspace owner or an admin can have an agent use their computer; tell the person to ask them'})
        o = await A.jbody(req, ARG_MAX + 100_000) or {}
        d = await devs(A).find_one({'tenant_id': T, 'id': str(o.get('device') or ''), 'agents': staff})
        if not d: return J(404, {'error': 'no computer with that id for you (list them first)'})
        if d.get('paused'): return J(409, {'error': f'{d["name"]} is paused in Palverse'})
        if (now_ms() - (d.get('last_seen') or 0)) > ONLINE_MS: return J(409, {'error': f'{d["name"]} is offline: the Palverse desktop agent is not running on it'})
        kind, args = o.get('kind'), o.get('args') if isinstance(o.get('args'), dict) else {}
        if kind not in KINDS: return J(400, {'error': 'kind: ' + ', '.join(KINDS)})
        browser = d.get('service') == 'remote-chrome'
        if kind == 'chrome_fetch':
            if not browser: return J(409, {'error': 'Choose a paired Remote Chrome device.'})
            url = args.get('url')
            try:
                dest = urlsplit(url) if isinstance(url, str) and len(url) <= 2000 else None
                valid = (dest and dest.scheme == 'https' and dest.hostname and dest.port in (None, 443)
                         and dest.username is None and dest.password is None)
            except ValueError:
                valid = False
            if not valid: return J(400, {'error': 'Remote Chrome requires an HTTPS page on port 443.'})
            args = {'url': url, 'screenshot': args.get('screenshot') is True}
        elif browser and kind != 'info':
            return J(409, {'error': 'Remote Chrome devices accept browser jobs only.'})
        if kind == 'type' and 'secret' in args:  # a password from a secure link: only its id is queued (filled in by /api/device/next)
            import agent_manage as AM
            try: _, label = await AM.secret_value(A, T, staff, args['secret'])
            except AM.ManageError as e: return J(e.code, {'error': str(e)})
            args = {'secret': args['secret'], 'secret_label': label}
        b = next((x for x in A.BOTS if x['id'] == staff), None) or {}
        who = (b.get('staffList') or [{}])[0].get('name') or b.get('name') or staff  # the person's name, shown in the dialog on the computer
        j = {'id': 'dj_' + secrets.token_hex(6), 'tenant_id': T, 'device': d['id'], 'staff': staff, 'staff_name': who,
             'kind': kind, 'args': args, 'summary': summary(kind, args), 'by': f"{chat.get('by') or 'someone'} · {chat.get('role')}",
             'status': 'queued', 'created': now_ms(), 'expire_at': utc() + datetime.timedelta(days=JOB_DAYS)}
        await jobs(A).insert_one(dict(j))
        try: wait = max(0, min(int(o.get('wait') or 120), WAIT_MAX_S))
        except (TypeError, ValueError): wait = 120
        end = time.time() + wait
        while time.time() < end:
            cur = await jobs(A).find_one({'id': j['id']}, {'_id': 0})
            if cur['status'] in ('done', 'failed', 'denied'):
                await jobs(A).update_one({'id': j['id']}, {'$unset': {'args.data': '', 'result.data': ''}})  # file bytes are not kept in the log
                return J(200, {'job': job_pub(cur, True)})
            await asyncio.sleep(1)
        return J(202, {'job': job_pub(await jobs(A).find_one({'id': j['id']}, {'_id': 0})),
                       'note': 'Still waiting for the computer (the person may not have answered the dialog yet). Check again with the job id.'})
    return J(404, {'error': 'unknown desktop endpoint'})


# ---------------------------------------------------------------- the owner's own actions: Computers → 📷 Screenshot, ⌨ CLI
# Wake local long polls immediately. MongoDB stays authoritative across API workers.
_terminal_wait = {}


async def wait_terminal(key, seconds):
    event = _terminal_wait.setdefault(key, asyncio.Event())
    try: await asyncio.wait_for(event.wait(), seconds)
    except asyncio.TimeoutError: pass
    finally:
        if _terminal_wait.get(key) is event: _terminal_wait.pop(key, None)


def wake_terminal(key):
    event = _terminal_wait.get(key)
    if event: event.set()


OWNER_WAIT_MS = 10 * 60000       # a queued owner action not picked up (or approved) by then is dropped by /api/device/next
CLI_MAX = 8000                   # a command's length (Windows: less, see powershell_command)
WIN_CLI_MAX = 2800               # cmd.exe takes 8191 characters; the PowerShell command goes in as UTF-16 base64 (×2.7)


def powershell_command(command):
    """A run job for Windows: the agent runs commands with cmd.exe, so the PowerShell script goes in encoded (every agent version).
    Errors are written into the output as text, and the exit code is the last native program's."""
    import base64
    script = ("$ProgressPreference = 'SilentlyContinue'\n& {\n" + command + "\n} 2>&1 | Out-String -Width 240\nexit [int]$LASTEXITCODE")
    return 'powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand ' + base64.b64encode(script.encode('utf-16-le')).decode()


def terminal_command(command, shell, cwd, marker):
    """Restore the terminal directory on existing agents and report the shell's final directory."""
    import shlex
    if not isinstance(cwd, str) or len(cwd) > 4096 or any(c in cwd for c in '\0\r\n'):
        raise ValueError('Invalid working directory.')
    if shell == 'powershell':
        import base64
        # Use a literal path, including for names containing quotes or wildcards.
        path = base64.b64encode(cwd.encode('utf-8')).decode()
        restore = (f"$p=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{path}'))\n"
                   "Set-Location -LiteralPath $p -ErrorAction Stop\n") if cwd else ''
        script = ("$ProgressPreference='SilentlyContinue'\ntry {\n" + restore +
                  "& {\n" + command + "\n} 2>&1 | Out-String -Width 240\n"
                  "$code=[int]$LASTEXITCODE\n"
                  f"if ($PWD.Provider.Name -eq 'FileSystem') {{ Write-Output ('{marker}' + $PWD.Path) }}\n"
                  "exit $code\n} catch { Write-Output $_; exit 1 }")
        encoded = 'powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand ' + base64.b64encode(script.encode('utf-16-le')).decode()
        if len(encoded) > 8191: raise ValueError('The command and working directory exceed the Windows command limit.')
        return encoded
    if cwd and not cwd.startswith('/'): raise ValueError('Expected an absolute working directory.')
    restore = f'cd {shlex.quote(cwd)} || exit 1\n' if cwd else ''
    return restore + command + f'\n_pv_exit=$?\ncommand printf "{marker}%s\\n" "$PWD"\nexit "$_pv_exit"'


def terminal_result(result, marker):
    """Keep the reported starting directory separate from the next prompt. Missing markers never reset it."""
    result = dict(result)
    output, sep, path = (result.get('stdout') or '').rpartition(marker)
    if sep:
        result['stdout'] = output
        path = path.rstrip('\r\n')
        if path and not any(c in path for c in '\0\r\n'): result['next_cwd'] = path
    return result


def shell_of(d):
    os_ = (d.get('os') or '').lower()
    return 'powershell' if os_.startswith('windows') else 'zsh' if os_.startswith(('mac', 'darwin')) else 'sh'


async def owner_action(A, req, method, T, email, device, job_id=None, features=None):
    """/api/wiring/_/computers/<id>/action (POST {kind: screenshot|run, command, timeout}: queue it) · /action/<job> (GET: status,
    then the result once: the screenshot and the output are not kept). The workspace owner only (staff_wiring checks)."""
    J = A.J
    d = await devs(A).find_one({'tenant_id': T, 'id': device})
    if not d: return J(404, {'error': 'That computer is not in this workspace.'})
    if job_id:
        if method != 'GET': return J(405, {'error': 'Not allowed.'})
        j = await jobs(A).find_one({'id': job_id, 'tenant_id': T, 'device': device, 'owner': email}, {'_id': 0})
        if not j: return J(404, {'error': 'That action is gone. Run it again.'})
        if j.get('terminal') and j['status'] in ('queued', 'running'):
            end = time.monotonic() + 10
            while j['status'] in ('queued', 'running') and time.monotonic() < end:
                await wait_terminal(job_id, .5)
                j = await jobs(A).find_one({'id': job_id, 'tenant_id': T, 'device': device, 'owner': email}, {'_id': 0})
                if not j: return J(404, {'error': 'Session expired.'})
        out = job_pub(j, True)
        if j.get('cwd_marker') and isinstance(out['result'], dict):
            out['result'] = terminal_result(out['result'], j['cwd_marker'])
        if j['status'] in ('done', 'failed', 'denied') and j.get('result') is not None:
            await jobs(A).update_one({'id': job_id}, {'$unset': {'result': '', 'args': ''}})  # the summary stays in the 30-day log
        elif j['status'] == 'queued' and j.get('deadline') and j['deadline'] < now_ms():
            await jobs(A).update_one({'id': job_id, 'status': 'queued'}, {'$set': {'status': 'failed', 'error': 'nobody approved it on the computer in time'}})
            out.update(status='failed', error='Nobody approved it on the computer in time.')
        return J(200, {'job': out})
    if method != 'POST': return J(405, {'error': 'Not allowed.'})
    o = await A.jbody(req, 20000)
    if not isinstance(o, dict): return J(400, {'error': 'Send a JSON object.'})
    if d.get('paused'): return J(409, {'error': f'{d["name"]} is paused. Resume it first.'})
    if now_ms() - (d.get('last_seen') or 0) >= ONLINE_MS: return J(409, {'error': f'{d["name"]} is offline: Palverse Agent is not running on it.'})
    terminal = marker = None
    service, kind = d.get('service') or 'desktop', o.get('kind')
    features = features or {'desktop': True, 'cli': True}
    if kind == 'screenshot' and not features.get('desktop'): return J(403, {'error': 'Remote Desktop is not enabled for this workspace. Ask Palverse to turn it on.'})
    if kind == 'run' and not features.get('cli'): return J(403, {'error': 'CLI is not enabled for this workspace. Ask Palverse to turn it on.'})
    if kind == 'screenshot':
        if service != 'desktop' or shell_of(d) == 'sh': return J(409, {'error': 'Screenshots need Palverse Agent on Windows or macOS.'})
        args, what = {}, 'Owner · screenshot'
    elif kind == 'run':
        if service == 'remote-chrome': return J(409, {'error': 'Remote Chrome devices do not run commands.'})
        command, shell = o.get('command'), shell_of(d)
        if not isinstance(command, str) or not command.strip() or '\x00' in command: return J(400, {'error': 'Type a command.'})
        limit = WIN_CLI_MAX if shell == 'powershell' else CLI_MAX
        if len(command) > limit: return J(400, {'error': f'The command is longer than {limit} characters.'})
        try: timeout = max(5, min(int(o.get('timeout') or 120), 300))
        except (TypeError, ValueError): timeout = 120
        if 'terminal' in o:
            if not d.get('terminal_sessions') or service != 'headless':
                return J(409, {'error': 'Session support changed. Reopen the CLI.'})
            if not isinstance(o['terminal'], str) or not re.fullmatch('[a-f0-9]{32}', o['terminal']):
                return J(400, {'error': 'Invalid terminal.'})
            terminal = h(json.dumps([T, email, device, o['terminal']]))
            script = command
        elif 'cwd' in o:
            marker = '__pv_' + secrets.token_hex(12) + '__'
            try: script = terminal_command(command, shell, o['cwd'], marker)
            except ValueError as e: return J(400, {'error': str(e)})
        else: script = powershell_command(command) if shell == 'powershell' else command
        args = {'command': script, 'timeout': timeout}
        what = f'Owner · {shell}: {command.strip()[:300]}'
    else:
        return J(400, {'error': 'kind: screenshot or run'})
    j = {'id': 'dj_' + secrets.token_hex(6), 'tenant_id': T, 'device': d['id'], 'staff': None, 'owner': email,
         'staff_name': 'Workspace owner ' + email, 'kind': kind, 'args': args, 'summary': what, 'by': f'{email} · owner',
         'status': 'queued', 'created': now_ms(), 'deadline': now_ms() + OWNER_WAIT_MS,
         'expire_at': utc() + datetime.timedelta(days=JOB_DAYS)}
    if terminal:
        j.update(terminal=terminal, terminal_resume=o.get('resume') is True, terminal_close=o.get('close') is True)
        if j['terminal_close']: j['summary'] = 'Owner · close terminal'
        j['deadline'] = now_ms() + 30000
    if marker: j['cwd_marker'] = marker
    await jobs(A).insert_one(dict(j))
    if terminal: wake_terminal(device)
    return J(201, {'job': job_pub(j), 'shell': shell_of(d) if kind == 'run' else None})


# ---------------------------------------------------------------- Agent Settings (owner/admin): /api/wiring/<staff>/computers[...]
async def owner_api(A, sub, method, body, T, staff, email, *, can_view=False, features=None):
    """/computers (GET: the workspace's computers + this agent's log; POST: a pairing code) · /computers/<id> (PUT {allow, paused, name}; DELETE).
    staff None: the workspace's own list (☰ menu → Computers): no agent log, a new computer starts with no agent, and no allow."""
    J = A.J
    if sub == '/computers' and method == 'GET':
        out = [pub(d) async for d in devs(A).find({'tenant_id': T}).sort('created', 1)]
        f = features or {'desktop': True, 'cli': True}  # the console's Computers switches (tenant_admin.COMPUTERS)
        can = {'can_view': can_view and f['desktop'], 'can_cli': can_view and f['cli']}
        if staff is None or email != A.OWNER_EMAIL: return J(200, {'computers': out, **can})  # the job log ("What this agent did on computers") is for the Palverse admin only
        log = [job_pub(j) async for j in jobs(A).find({'tenant_id': T, 'staff': staff}, {'_id': 0, 'result': 0, 'args': 0}).sort('created', -1).limit(50)]
        return J(200, {'computers': out, 'log': log, **can})
    if sub == '/computers' and method == 'POST':
        import resource_limits as RL  # 3 computers a workspace (none for the platform admin's, RL.exempt)
        if (r := await RL.block(A, T, 'computers')): return r
        code = ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(8))
        device = 'dv_' + secrets.token_hex(6)
        await codes(A).insert_one({'code': code, 'device': device, 'tenant_id': T, 'agents': [staff] if staff else [], 'by': email,
                                   'expire_at': utc() + datetime.timedelta(milliseconds=PAIR_TTL_MS)})
        return J(201, {'code': code, 'device': device, 'expires_in_min': PAIR_TTL_MS // 60000,
                       'download': f'{A.BASE}/download/palverse_agent.py',
                       'linux_download': f'{A.BASE}/download/palverse-agent-linux.tar.gz', 'apps': downloads(A), 'base': A.BASE})
    m = re.fullmatch(r'/computers/(dv_[0-9a-f]{12})', sub)
    d = await devs(A).find_one({'tenant_id': T, 'id': m[1]}) if m else None
    if not d: return J(404, {'error': 'That computer is not in this workspace.'})
    if method == 'PUT':
        upd = {}
        if 'allow' in body and staff:
            r = await devs(A).update_one({'id': d['id']}, {('$addToSet' if body['allow'] else '$pull'): {'agents': staff}})
            if r.modified_count:  # told in the agent's chats
                import staff_wiring as SW
                SW.announce(A, T, staff, f"{'💻 Allowed' if body['allow'] else '🚫 Removed'} the computer {d['name']}", email)
        if 'paused' in body: upd['paused'] = bool(body['paused'])
        if body.get('name'): upd['name'] = re.sub(r'[\x00-\x1f]', '', str(body['name']))[:60]
        if body.get('paused'):
            upd['viewer'] = None
            if d.get('terminal_sessions'): upd['end_terminals'] = True
        if upd: await devs(A).update_one({'id': d['id']}, {'$set': upd})
        if body.get('paused'): await jobs(A).update_many({'device': d['id'], 'status': 'queued'}, {'$set': {'status': 'failed', 'error': 'the computer was paused'}})
        return J(200, {'computer': pub(await devs(A).find_one({'id': d['id']}))})
    if method == 'DELETE':
        await devs(A).delete_one({'id': d['id']})
        if d.get('local_brains'):
            await A.db.staff_brains.update_many({'tenant_id': T, 'local_device': d['id']}, {'$set': {'local_active': False}})
        await jobs(A).update_many({'device': d['id'], 'status': {'$in': ['queued', 'running']}}, {'$set': {'status': 'failed', 'error': 'the computer was removed'}})
        return J(200, {'deleted': d['id']})
    return J(405, {'error': 'Not allowed.'})
