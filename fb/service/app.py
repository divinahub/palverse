"""palverse-fb: READ-ONLY Facebook group reader for Palverse Channels (headless Chromium, logged in with cookies the owner
pastes; the password is never used). Same contract as palverse-zalo: /sessions/<key>/(status|connect|cancel|follow|chats), DELETE.
Rules: never posts, comments, reacts, joins, or opens Messenger/profile/feed; only groups the account already joined and the owner
follows; new posts only (first-seen time). Never logs cookies or post text. Facebook forbids automated access (Meta Terms 3.2):
use a spare account; a checkpoint/login page stops the session (status needs_reconnect)."""
import asyncio, hmac, json, os, random, re, time
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

SESS = os.environ.get('FB_SESSIONS', '/sessions'); PV = os.environ.get('PV_URL', 'http://palverse-web:80').rstrip('/')
TOKEN = open(os.environ.get('FB_TOKEN_FILE', '/secrets/token.txt'), encoding='utf-8').read().strip()
HEADLESS = os.environ.get('FB_HEADLESS', '0') == '1'
MAX = int(os.environ.get('FB_MAX_SESSIONS', '3')); EVERY = int(os.environ.get('FB_EVERY_S', str(3 * 3600))); PER_GROUP = 25; MAX_GROUPS = 10
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36'
BASE = 'https://www.facebook.com'
KEY_RE = re.compile(r'^[A-Za-z0-9_-]{1,120}$'); GID_RE = re.compile(r'^fb:[A-Za-z0-9._-]{1,100}$')
NOT_GROUPS = {'joins', 'feed', 'discover', 'create', 'notifications', 'search', 'your_groups', 'learn', 'manage'}
S: dict = {}; BUF: list = []; T0 = time.time(); LOCK = asyncio.Lock()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

def log(*a): print(time.strftime('%Y-%m-%dT%H:%M:%S'), *a, flush=True)
def now(): return int(time.time() * 1000)
def d(k): return os.path.join(SESS, k)
def J(c, o): return JSONResponse(o, status_code=c)

class Sess:
    def __init__(s, key, tenant, staff):
        s.key, s.tenant, s.staff = key, tenant, staff; s.status, s.error = 'disconnected', None
        s.follow, s.groups, s.last_sync, s.last_run, s.seen = set(), {}, None, 0, []
    def pub(s): return {'status': s.status, 'error': s.error, 'last_sync': s.last_sync, 'followed': len(s.follow), 'last_run': s.last_run or None}
    def save(s):
        os.makedirs(d(s.key), mode=0o700, exist_ok=True)
        json.dump({'tenant': s.tenant, 'staff': s.staff, 'follow': sorted(s.follow), 'last_sync': s.last_sync, 'groups': s.groups, 'last_run': s.last_run},
                  open(os.path.join(d(s.key), 'meta.json'), 'w'))
        json.dump(s.seen[-5000:], open(os.path.join(d(s.key), 'seen.json'), 'w'))
    def cookies(s):
        try: return json.load(open(os.path.join(d(s.key), 'cookies.json')))
        except Exception: return None

# ---- page reading (pure functions take page.evaluate results, so they can be tested without Facebook) ----
JS_GROUPS = '''() => [...document.querySelectorAll('a[href*="/groups/"]')].map(a => [a.href, (a.innerText || a.getAttribute('aria-label') || '').trim()])'''
# text: Facebook's story-message marker, else  the dir=auto blocks that belong to the post's own
# article - nested articles are comments and are skipped
JS_POSTS = '''() => [...document.querySelectorAll('div[role="feed"] > div, div[role="article"][aria-posinset]')].map(p => {
  const art = p.matches('[role=article]') ? p : p.querySelector('[role=article]') || p;
  const msg = p.querySelector('[data-ad-rendering-role="story_message"], [data-ad-preview="message"], [data-ad-comet-preview="message"]');
  const own = [...art.querySelectorAll('div[dir=auto]')].filter(d => (d.closest('[role=article]') || art) === art && !(d.parentElement && d.parentElement.closest('div[dir=auto]') && art.contains(d.parentElement.closest('div[dir=auto]'))));
  const links = [...art.querySelectorAll('a[href]')].filter(a => (a.closest('[role=article]') || art) === art).map(a => a.href);
  const au = art.querySelector('h2 a, h3 a, h4 a, strong a');
  return { text: msg ? msg.innerText : own.map(d => d.innerText.trim()).filter(t => t.length > 1).join('\\n'), links, author: au ? au.innerText : '', author_href: au ? au.href : '' }; })'''

def parse_groups(rows):
    """[(href, label)] from the 'your groups' page -> {group key: name}"""
    out = {}
    for href, label in rows:
        m = re.match(r'^https://(?:www|web|m)\.facebook\.com/groups/([A-Za-z0-9._-]{1,100})/?(?:\?.*)?$', href or '')
        if not m or m.group(1).lower() in NOT_GROUPS: continue
        name = re.sub(r'\s+', ' ', (label or '')).strip()
        if name and len(name) < 200 and m.group(1) not in out and not re.match(r'^(last active|joined|you last visited)', name, re.I): out[m.group(1)] = name
    return out

def parse_posts(raw, gkey):
    """page posts -> [{id, text, sender, sender_id}]; posts without a permalink id or text are skipped"""
    out, ids = [], set()
    for p in raw:
        text = (p.get('text') or '').replace('See more', '').strip()
        pid = next((m.group(1) for h in p.get('links') or [] for m in [re.search(r'/groups/[^/]+/(?:posts|permalink)/(\d{5,25})', h or '')] if m), None)
        if not pid or not text or pid in ids: continue
        ids.add(pid); ah = p.get('author_href') or ''
        uid = (re.search(r'/user/(\d{3,25})', ah) or re.search(r'[?&]id=(\d{3,25})', ah) or [None, None])[1]
        out.append({'id': pid, 'text': text[:8000], 'sender': (p.get('author') or '').strip()[:120] or None, 'sender_id': uid})
    return out

def blocked(url):
    u = (url or '').lower(); return '/checkpoint' in u or '/login' in u or 'login.php' in u or '/recover' in u

async def browser_ctx(pw, s):
    """A persistent profile per account (cookies, storage and history survive between runs, as in a
    real browser) and a headed Chromium under Xvfb (FB_HEADLESS=0, the container default) - Facebook flags headless Chromium sooner.
    The pasted cookies seed the profile; Facebook's refreshed cookies then live on in the profile."""
    prof = os.path.join(d(s.key), 'profile'); os.makedirs(prof, mode=0o700, exist_ok=True)
    ctx = await pw.chromium.launch_persistent_context(prof, headless=HEADLESS, locale='en-US', viewport={'width': 1280, 'height': 900},
                                                      args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'], **({'user_agent': UA} if HEADLESS else {}))
    have = {c['name'] for c in await ctx.cookies(BASE)}
    ck = {n: v for n, v in (s.cookies() or {}).items() if v and n not in have}
    if ck: await ctx.add_cookies([{'name': n, 'value': v, 'domain': '.facebook.com', 'path': '/', 'secure': True, 'httpOnly': n != 'c_user', 'sameSite': 'None'} for n, v in ck.items()])
    await ctx.route('**/*', lambda r: r.abort() if r.request.resource_type in ('image', 'media', 'font') else r.continue_())
    return ctx, ctx

async def pause(a=2.0, b=5.0): await asyncio.sleep(random.uniform(a, b))

async def sync_groups(s, ctx):
    pg = await ctx.new_page()
    try:
        await pg.goto(BASE + '/groups/joins/?nav_source=tab', wait_until='domcontentloaded', timeout=45000); await pause()
        if blocked(pg.url): raise PermissionError('Facebook asked to log in or check the account')
        for _ in range(4): await pg.mouse.wheel(0, 2500); await pause(1.5, 3)
        g = parse_groups(await pg.evaluate(JS_GROUPS))
        s.groups = {k: {'name': v, 'last_at': (s.groups.get(k) or {}).get('last_at')} for k, v in g.items()}; s.last_sync = now(); s.save(); return len(g)
    finally: await pg.close()

async def read_group(s, ctx, gkey):
    pg = await ctx.new_page(); new = 0
    try:
        await pg.goto(f'{BASE}/groups/{gkey}/?sorting_setting=CHRONOLOGICAL', wait_until='domcontentloaded', timeout=45000); await pause(3, 6)
        if blocked(pg.url): raise PermissionError('Facebook asked to log in or check the account')
        for _ in range(3): await pg.mouse.wheel(0, 2200); await pause(2, 4)
        for b in (await pg.query_selector_all('div[role="feed"] div[role="button"]:text-is("See more")'))[:15]:  # expands text only
            try: await b.click(timeout=2000)
            except Exception: pass
        seen = set(s.seen); name = (s.groups.get(gkey) or {}).get('name')
        for p in parse_posts(await pg.evaluate(JS_POSTS), gkey)[:PER_GROUP]:
            if p['id'] in seen: continue
            s.seen.append(p['id']); new += 1
            BUF.append({'tenant': s.tenant, 'staff': s.staff, 'provider': 'facebook', 'chat': 'fb:' + gkey, 'chat_name': name, 'kind': 'group', 'id': p['id'],
                        'sender': p['sender'], 'sender_id': p['sender_id'], 'from_me': False, 'ts': now(), 'text': p['text']})
        if new: s.groups.setdefault(gkey, {'name': name})['last_at'] = now()
        return new
    finally: await pg.close()

async def run(s, groups_only=False):
    """One visit: (re)load joined groups, then read followed groups. Serialised: one browser at a time."""
    from playwright.async_api import async_playwright
    async with LOCK:
        if S.get(s.key) is not s or not s.cookies(): return
        try:
            async with async_playwright() as pw:
                br, ctx = await browser_ctx(pw, s)
                try:
                    if groups_only or not s.groups or not s.last_sync or now() - s.last_sync > 24 * 3600000: await sync_groups(s, ctx)
                    s.status, s.error = 'connected', None
                    if not groups_only:
                        n = 0
                        for g in sorted(s.follow)[:MAX_GROUPS]:
                            n += await read_group(s, ctx, g[3:]); await pause(8, 20)
                        s.last_run = now(); log('session', s.key, 'read', len(s.follow), 'groups,', n, 'new posts')
                finally: await br.close()
        except PermissionError as e: s.status, s.error = 'needs_reconnect', str(e); log('session', s.key, 'blocked by Facebook')
        except Exception as e: s.status, s.error = 'error', 'could not read Facebook right now'; log('session', s.key, 'run failed', type(e).__name__)
        s.save()

async def flush():
    global BUF
    if not BUF: return
    import httpx
    items, BUF = BUF[:300], BUF[300:]
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(PV + '/api/channels/_ingest', json={'items': items}, headers={'authorization': 'Bearer ' + TOKEN})
            if r.status_code != 200: raise RuntimeError(f'HTTP {r.status_code}')
    except Exception as e: log('push failed', str(e)[:80], len(items), 'queued'); BUF = (items + BUF)[:5000]

async def loop():
    while True:
        await asyncio.sleep(30); await flush()
        for s in list(S.values()):
            if s.status == 'connected' and s.follow and time.time() * 1000 - (s.last_run or 0) > EVERY * 1000 * random.uniform(0.9, 1.2): await run(s)

def resume():
    os.makedirs(SESS, exist_ok=True)
    for k in os.listdir(SESS):
        try:
            m = json.load(open(os.path.join(d(k), 'meta.json')))
            s = Sess(k, m['tenant'], m['staff']); s.follow, s.groups, s.last_sync, s.last_run = set(m.get('follow') or []), m.get('groups') or {}, m.get('last_sync'), m.get('last_run') or 0
            try: s.seen = json.load(open(os.path.join(d(k), 'seen.json')))
            except Exception: pass
            s.status = 'connected' if s.cookies() else 'disconnected'; S[k] = s
        except Exception: log('resume', k, 'skipped')

XVFB = None
@app.on_event('startup')
async def start():
    global XVFB
    os.umask(0o077)
    if not HEADLESS and not os.environ.get('DISPLAY'):  # headed Chromium needs a virtual display; started here (xvfb-run hangs as a container's PID 1)
        import subprocess
        XVFB = subprocess.Popen(['Xvfb', ':99', '-screen', '0', '1280x900x24', '-nolisten', 'tcp'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.environ['DISPLAY'] = ':99'
    resume(); asyncio.create_task(loop()); log('palverse-fb ready,', len(S), 'sessions,', 'headless' if HEADLESS else 'headed (Xvfb :99)')

@app.middleware('http')
async def auth(req: Request, nxt):
    if req.url.path == '/health': return await nxt(req)
    a = req.headers.get('authorization', '')
    if not hmac.compare_digest(a.encode(), ('Bearer ' + TOKEN).encode()): return J(401, {'error': 'invalid token'})
    return await nxt(req)

@app.get('/health')
def health(): return {'ok': True, 'sessions': len(S), 'connected': sum(s.status == 'connected' for s in S.values()), 'queued': len(BUF), 'uptime_s': int(time.time() - T0)}

@app.get('/sessions')
def sessions(tenant: str = ''): return {'sessions': [{'staff': s.staff, **s.pub()} for s in S.values() if not tenant or s.tenant == tenant]}

@app.get('/sessions/{k}/status')
def status(k: str): s = S.get(k); return s.pub() if s else {'status': 'disconnected'}

@app.post('/sessions/{k}/connect')
async def connect(k: str, req: Request):
    if not KEY_RE.match(k): return J(404, {'error': 'bad key'})
    o = await req.json(); cu, xs, datr = str(o.get('c_user') or '').strip(), str(o.get('xs') or '').strip(), str(o.get('datr') or '').strip()
    if not re.fullmatch(r'\d{5,20}', cu) or not re.fullmatch(r'[A-Za-z0-9%:_.\-]{20,400}', xs) or (datr and not re.fullmatch(r'[A-Za-z0-9_.\-]{10,80}', datr)):
        return J(400, {'error': 'paste the c_user (digits) and xs cookie values exactly'})
    if k not in S and len(S) >= MAX: return J(409, {'error': f'max {MAX} Facebook sessions'})
    s = S.get(k) or Sess(k, str(o.get('tenant')), str(o.get('staff'))); S[k] = s
    os.makedirs(d(k), mode=0o700, exist_ok=True)
    with open(os.path.join(d(k), 'cookies.json'), 'w') as f: json.dump({'c_user': cu, 'xs': xs, **({'datr': datr} if datr else {})}, f)
    os.chmod(os.path.join(d(k), 'cookies.json'), 0o600)
    s.status, s.error = 'checking', None; s.save()
    await run(s, groups_only=True)  # check the login and load joined groups (no posts read yet)
    if s.status != 'connected': os.remove(os.path.join(d(k), 'cookies.json')); s.save()  # never keep cookies that do not work
    return s.pub()

@app.post('/sessions/{k}/cancel')
def cancel(k: str):
    s = S.get(k)
    if s and s.status == 'connected': return J(409, {'error': 'connected; use DELETE to disconnect'})
    S.pop(k, None); return {'status': 'disconnected'}

@app.delete('/sessions/{k}')
def delete(k: str):
    if not KEY_RE.match(k): return J(404, {'error': 'bad key'})
    S.pop(k, None)
    import shutil; shutil.rmtree(d(k), ignore_errors=True); return {'status': 'disconnected'}

@app.put('/sessions/{k}/follow')
async def follow(k: str, req: Request):
    s = S.get(k)
    if not s: return J(409, {'error': 'not connected'})
    s.follow = {x for x in (await req.json()).get('ids') or [] if GID_RE.match(str(x))}; s.save(); return {'followed': len(s.follow)}

@app.get('/sessions/{k}/chats')
async def chats(k: str, refresh: str = ''):
    s = S.get(k)
    if not s or s.status != 'connected': return J(409, {'error': 'not connected'})
    if refresh == '1': await run(s, groups_only=True)
    return {'last_sync': s.last_sync, 'chats': [{'id': 'fb:' + g, 'name': v.get('name') or 'Group', 'kind': 'group', 'members': None, 'last_at': v.get('last_at')} for g, v in s.groups.items()]}
