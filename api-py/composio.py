"""Composio: hundreds of apps (Gmail, Slack, GitHub, Notion, ...) for a workspace's agents through one MCP server (docs/composio.md).

Each workspace uses its own Composio project API key (tool_accounts {tenant_id, tool: 'composio', key_enc, hint}).
In Composio the workspace is one user (user_id 'pv_<tenant>'), so the apps it connects are shared by all of its agents.
A Composio session (REST v3.1 tool_router/session) gives that user an MCP URL; it is cached on the tool_accounts row and
sent, with the key in x-api-key, as this turn's MCP server named composio to agents that have the Composio tool.
Apps are connected in the ☰ menu -> Connectors -> Composio -> Apps (a hosted Composio sign-in link) or by the agent in
chat (Composio's COMPOSIO_MANAGE_CONNECTIONS tool returns the same kind of link)."""
import asyncio, json, re, time, urllib.error, urllib.parse, urllib.request

API = 'https://backend.composio.dev/api/v3.1'
UA, HTTP_TIMEOUT = 'Palverse/1', 20
SESSION_TTL_MS = 12 * 3600 * 1000  # a session is reused for half a day, then a fresh one is made
KEY_RE = re.compile(r'^[!-~]{10,500}$')
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')
ACCOUNT_RE = re.compile(r'^[A-Za-z0-9_-]{4,80}$')
MCP_URL_RE = re.compile(r'^https://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/%-]*)?$')  # what the agent host accepts (remote_agents.workspace_mcp)


class ComposioError(Exception):
    def __init__(self, code, msg): super().__init__(msg); self.code = code


def now_ms(): return int(time.time() * 1000)
def tacc(A): return A.db.tool_accounts
def user_id(T): return 'pv_' + T
def callback(A): return f'{A.BASE}/?composio=connected'  # back to the office after a sign-in


def http(key, method, path, body=None, query=None):
    """-> parsed JSON. Blocking (run in a thread). Raises ComposioError with Composio's message."""
    url = API + path + ('?' + urllib.parse.urlencode(query, doseq=True) if query else '')
    rq = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                headers={'x-api-key': key, 'User-Agent': UA, 'Accept': 'application/json', **({'Content-Type': 'application/json'} if body is not None else {})})
    try:
        with urllib.request.urlopen(rq, timeout=HTTP_TIMEOUT) as r: raw = r.read(2_000_000)
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read(200_000) or b'{}')
        except ValueError: d = {}
        err = d.get('error') if isinstance(d, dict) else None
        msg = (err.get('message') if isinstance(err, dict) else err) or (d.get('message') if isinstance(d, dict) else None) or f'HTTP {e.code}'
        if e.code in (401, 403):  # Composio's own reason (it shows the key masked, e.g. "Invalid API key: ak_**x1y2"), so a wrong kind of key is visible
            fix = err.get('suggested_fix') if isinstance(err, dict) else ''
            raise ComposioError(400, f'Composio did not accept the API key: {msg}' + (f' ({fix})' if fix and fix not in msg else '')
                                     + ' Use a project API key from platform.composio.dev → your project → Settings → API keys.') from None
        raise ComposioError(404 if e.code == 404 else 502, f'Composio: {msg}') from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ComposioError(502, f'Composio cannot be reached ({getattr(e, "reason", e)}).') from None
    try: return json.loads(raw or b'{}')
    except ValueError: raise ComposioError(502, 'Composio answered with something that is not JSON.') from None


async def call(key, method, path, body=None, query=None): return await asyncio.to_thread(http, key, method, path, body, query)


async def row(A, T): return await tacc(A).find_one({'tenant_id': T, 'tool': 'composio'})


async def key_of(A, T):
    d = await row(A, T)
    if not d: raise ComposioError(409, 'Connect Composio first (the ☰ menu → Connectors → Composio).')
    return d, A.dec_key(d['key_enc'])


# ---------------------------------------------------------------- the workspace's key
async def save_key(A, T, key, email, hint):
    key = str(key or '').strip()
    if not KEY_RE.match(key): raise ComposioError(400, 'Paste your Composio API key (platform.composio.dev → Settings → API keys).')
    await call(key, 'GET', '/toolkits', query={'limit': 1})  # a wrong key answers 401
    await tacc(A).update_one({'tenant_id': T, 'tool': 'composio'}, {'$set': {'key_enc': A.enc_key(key), 'hint': hint(key), 'updated': now_ms(), 'by': email},
                                                                     '$unset': {'session_id': '', 'mcp_url': '', 'session_at': '', 'sessions': '', 'catalog': '', 'catalog_at': ''}}, upsert=True)
    asyncio.create_task(warm(A, T))  # Connectors' apps are looked up now, while the person reads the confirmation
    return 'Composio connected. Connect your apps below (Connect opens each one\'s sign-in), or let an agent send you a sign-in link.'


async def forget(A, T): await tacc(A).delete_one({'tenant_id': T, 'tool': 'composio'})  # its apps stay in the Composio project


# ---------------------------------------------------------------- the workspace's Composio session (its MCP URL)
def clean_apps(apps):
    """An agent's Composio apps (Agent Settings → Tools): toolkit slugs, or None = every app the workspace connected."""
    if apps is None: return None
    if not isinstance(apps, list) or len(apps) > 100 or not all(isinstance(x, str) and SLUG_RE.match(x) for x in apps): raise ComposioError(400, 'apps: a list of Composio app names')
    return sorted(set(apps))


async def app_session(A, T, apps, fresh=False):
    """-> (key, session_id, mcp_url) of a session that has only these apps (Composio's toolkits allowlist), cached per list."""
    d, key = await key_of(A, T)
    k = ','.join(apps); c = (d.get('sessions') or {}).get(k) or {}
    if not fresh and c.get('id') and c.get('url') and now_ms() - (c.get('at') or 0) < SESSION_TTL_MS: return key, c['id'], c['url']
    s = await call(key, 'POST', '/tool_router/session', {'user_id': user_id(T), 'toolkits': {'enable': apps}, 'manage_connections': {'enable': True, 'callback_url': callback(A)}})
    sid, url = s.get('session_id'), (s.get('mcp') or {}).get('url')
    if not sid or not isinstance(url, str): raise ComposioError(502, 'Composio did not return an MCP address for the session.')
    if not MCP_URL_RE.match(url): raise ComposioError(502, 'Composio returned an MCP address the agents cannot use: ' + url[:200])
    sess = {kk: v for kk, v in (d.get('sessions') or {}).items() if now_ms() - (v.get('at') or 0) < SESSION_TTL_MS}  # old lists drop out
    sess[k] = {'id': sid, 'url': url, 'at': now_ms()}
    await tacc(A).update_one({'_id': d['_id']}, {'$set': {'sessions': dict(list(sess.items())[-50:])}})
    return key, sid, url


async def session(A, T, fresh=False):
    """-> (key, session_id, mcp_url): the cached session, or a new one."""
    d, key = await key_of(A, T)
    if not fresh and d.get('session_id') and d.get('mcp_url') and now_ms() - (d.get('session_at') or 0) < SESSION_TTL_MS:
        return key, d['session_id'], d['mcp_url']
    s = await call(key, 'POST', '/tool_router/session', {'user_id': user_id(T), 'manage_connections': {'enable': True, 'callback_url': callback(A)}})
    sid, url = s.get('session_id'), (s.get('mcp') or {}).get('url')
    if not sid or not isinstance(url, str): raise ComposioError(502, 'Composio did not return an MCP address for the session.')
    if not MCP_URL_RE.match(url): raise ComposioError(502, 'Composio returned an MCP address the agents cannot use: ' + url[:200])
    await tacc(A).update_one({'_id': d['_id']}, {'$set': {'session_id': sid, 'mcp_url': url, 'session_at': now_ms()}})
    return key, sid, url


async def server(A, T, apps=None):
    """This turn's MCP server {'composio': {url, headers}}, or {} (no key, no apps chosen, or Composio unreachable: the turn goes on without it).
    apps: the agent's chosen apps (None: every app of the workspace, as before the choice existed)."""
    if not await row(A, T): return {}
    try: apps = clean_apps(apps)
    except ComposioError: apps = None
    if apps == []: return {}
    try: key, _, url = await (app_session(A, T, apps) if apps else session(A, T))
    except ComposioError as e:
        print(f'composio session for {T}: {e}', flush=True)
        return {}
    return {'composio': {'url': url, 'headers': {'x-api-key': key}}}


# ---------------------------------------------------------------- apps (connected accounts) and the toolkit list
def account_pub(x):
    tk = x.get('toolkit') or {}
    return {'id': x.get('id'), 'toolkit': tk.get('slug') or '', 'status': x.get('status') or '', 'alias': x.get('alias') or '', 'created': x.get('created_at') or ''}


async def accounts(A, T):
    _, key = await key_of(A, T)
    d = await call(key, 'GET', '/connected_accounts', query={'user_ids': user_id(T), 'limit': 100})
    return [account_pub(x) for x in d.get('items') or [] if isinstance(x, dict)]


async def toolkits(A, T, q=''):
    _, key = await key_of(A, T)
    q = re.sub(r'[^\w .-]', '', str(q or ''))[:60].strip()
    d = await call(key, 'GET', '/toolkits', query={'limit': 30, 'sort_by': 'usage', **({'search': q} if q else {})})
    out = []
    for x in d.get('items') or []:
        if not isinstance(x, dict) or not live(x) or not SLUG_RE.match(str(x.get('slug') or '')): continue
        m = x.get('meta') or {}
        logo = m.get('logo') if isinstance(m.get('logo'), str) and m['logo'].startswith('https://') else ''
        out.append({'slug': x['slug'], 'name': x.get('name') or x['slug'], 'logo': logo, 'description': (m.get('description') or '')[:200], 'no_auth': bool(x.get('no_auth'))})
    return out


# ---------------------------------------------------------------- the Connectors catalog (the ☰ menu -> Connectors)
# Groups of apps, each found in Composio's toolkit list by its usual slugs, then by name (Composio's slugs are not guessed: an app
# Composio does not have shows as unavailable). builtin: Palverse's own skill or channel does it (it is not connected here).
CATALOG = [
    ('Email', [('Mailbox (IMAP/SMTP)', [], 'email'), ('Gmail', ['gmail']), ('Outlook', ['outlook']), ('Brevo', ['brevo', 'sendinblue']), ('SendGrid', ['sendgrid'])]),
    ('Files', [('Google Drive', ['googledrive', 'google_drive']), ('Dropbox', ['dropbox']), ('OneDrive', ['one_drive', 'onedrive']), ('Box', ['box'])]),
    ('Office', [('Google Sheets', ['googlesheets', 'google_sheets']), ('Google Docs', ['googledocs', 'google_docs']), ('Google Slides', ['googleslides', 'google_slides'])]),
    ('Knowledge', [('Notion', ['notion']), ('Airtable', ['airtable'], 'airtable'), ('Confluence', ['confluence']), ('Evernote', ['evernote'])]),
    ('Communication', [('Slack', ['slack']), ('Discord', ['discord']), ('Telegram', ['telegram'], 'telegram'), ('Microsoft Teams', ['microsoft_teams', 'microsoftteams', 'teams'])]),
    ('Scheduling', [('Google Calendar', ['googlecalendar', 'google_calendar']), ('Calendly', ['calendly']), ('Outlook Calendar', ['outlook_calendar', 'outlookcalendar', 'outlook'])]),
    ('Project management', [('Trello', ['trello']), ('Asana', ['asana']), ('ClickUp', ['clickup']), ('Linear', ['linear']), ('Jira', ['jira'])]),
    ('Social media', [('Buffer', [], 'buffer'), ('Facebook', ['facebook']), ('Instagram', ['instagram']), ('YouTube', ['youtube']), ('LinkedIn', ['linkedin']), ('X', ['twitter', 'x'])]),
    ('Development', [('GitHub', ['github']), ('GitLab', ['gitlab']), ('Supabase', ['supabase'], 'supabase')]),
    ('Business', [('Stripe', ['stripe']), ('Shopify', ['shopify']), ('HubSpot', ['hubspot']), ('Salesforce', ['salesforce'])]),
]
CATALOG_TTL_MS = 24 * 3600 * 1000  # the apps found for a key are kept with it for a day (looking them up takes a while)
_TK = {}  # key hint -> (at, {app name: (slug, logo) or None}): the catalog's apps as this key's Composio has them, for an hour


def norm(v): return re.sub(r'[^a-z0-9]', '', str(v or '').lower())
def live(x): return x.get('deprecated') is not True  # Composio sends an object here ({toolkitId}) for live apps too
def logo_of(x): m = x.get('meta') or {}; return m.get('logo') if isinstance(m.get('logo'), str) and m['logo'].startswith('https://') else ''


async def find_app(key, name, slugs, gate):
    """(slug, logo) of one catalog app in Composio: its usual slugs first, then a search by its name. None: not in Composio."""
    async with gate:
        for sl in slugs:
            try: x = await call(key, 'GET', '/toolkits/' + urllib.parse.quote(sl))
            except ComposioError as e:
                if e.code == 404: continue
                raise
            if isinstance(x, dict) and SLUG_RE.match(str(x.get('slug') or '')) and live(x): return x['slug'], logo_of(x)
        d = await call(key, 'GET', '/toolkits', query={'search': name, 'limit': 10})
        hit = next((x for x in d.get('items') or [] if isinstance(x, dict) and live(x) and norm(x.get('name')) == norm(name) and SLUG_RE.match(str(x.get('slug') or ''))), None)
        return (hit['slug'], logo_of(hit)) if hit else None


async def resolve(key):
    hit = _TK.get(key[-8:])
    if hit and time.time() - hit[0] < 3600: return hit[1]
    gate, apps = asyncio.Semaphore(10), [(n, sl) for _, group in CATALOG for n, sl, *_ in group if sl]
    found = await asyncio.gather(*(find_app(key, n, sl, gate) for n, sl in apps))
    out = {n: f for (n, _), f in zip(apps, found)}
    _TK[key[-8:]] = (time.time(), out)
    return out


async def warm(A, T):
    try: await catalog(A, T)
    except Exception as e: print('composio catalog', type(e).__name__, str(e)[:120], flush=True)


async def catalog(A, T):
    """[{group, apps: [{name, slug, logo, status, account, builtin}]}]: the Connectors page, with this workspace's connections.
    Without a Composio key the groups are still listed (the built-in ones work; the others wait for the key)."""
    tks, conn = {}, {}
    if (d := await row(A, T)):
        _, key = await key_of(A, T)
        if d.get('catalog') and now_ms() - (d.get('catalog_at') or 0) < CATALOG_TTL_MS: tks = {k: tuple(v) if v else None for k, v in d['catalog'].items()}
        else:
            tks = await resolve(key)
            await tacc(A).update_one({'_id': d['_id']}, {'$set': {'catalog': {k: list(v) if v else None for k, v in tks.items()}, 'catalog_at': now_ms()}})
        for x in await accounts(A, T):  # the newest connection of each app
            conn.setdefault(x['toolkit'], x)
    out = []
    for group, apps in CATALOG:
        rows = []
        for name, slugs, *native in apps:
            slug, logo = tks.get(name) or (None, ''); c = conn.get(slug) if slug else None
            rows.append({'name': name, 'slug': slug, 'logo': logo, 'builtin': native[0] if native else None,
                         'status': (c or {}).get('status') or '', 'account': (c or {}).get('id') or ''})
        out.append({'group': group, 'apps': rows})
    return out


async def link(A, T, toolkit):
    """A hosted Composio sign-in link for one app; the person opens it, signs in and comes back to the office."""
    toolkit = str(toolkit or '').strip().lower()
    if not SLUG_RE.match(toolkit): raise ComposioError(400, 'Choose an app.')
    for fresh in (False, True):  # a session Composio no longer knows: make a new one and try once more
        key, sid, _ = await session(A, T, fresh)
        try: d = await call(key, 'POST', f'/tool_router/session/{urllib.parse.quote(sid)}/link', {'toolkit': toolkit, 'callback_url': callback(A)})
        except ComposioError as e:
            if e.code == 404 and not fresh: continue
            raise
        url = d.get('redirect_url')
        if not isinstance(url, str) or not url.startswith('https://'): raise ComposioError(502, 'Composio did not return a sign-in link.')
        return url


async def disconnect(A, T, account):
    account = str(account or '')
    if not ACCOUNT_RE.match(account): raise ComposioError(400, 'Unknown app connection.')
    if account not in {x['id'] for x in await accounts(A, T)}: raise ComposioError(404, 'That app is not connected to this workspace.')
    _, key = await key_of(A, T)
    await call(key, 'DELETE', f'/connected_accounts/{urllib.parse.quote(account)}')
    return 'App disconnected.'



# ---------------------------------------------------------------- Sign in with Composio (the main way; the API key is the advanced one)
# Composio Connect, Composio's hosted MCP server, signed in with OAuth (discovery, dynamic client registration, PKCE: mcp_pool.start_oauth).
# It gives an agent every app in the person's own Composio account; Palverse cannot list or limit those apps (no REST access with it),
# so it is switched on or off per agent like any workspace MCP server (wire.brain.mcp). Kept in the MCP pool under this name.
CONNECT_URL, CONNECT_NAME = 'https://connect.composio.dev/mcp', 'composio-connect'


async def connect_server(A, T):
    import mcp_pool as MP
    return await MP.coll(A).find_one({'tenant_id': T, 'url': CONNECT_URL})


def connect_pub(s):
    if not s: return None
    import mcp_pool as MP
    p = MP.pub(s); return {'id': p['id'], 'signed_in': bool(p['signed_in']), 'status': p['status'], 'error': p['error']}


async def connect_signin(A, T, email):
    """-> the Composio sign-in URL (a new tab); the workspace MCP server is made the first time."""
    import mcp_pool as MP, secrets as _s
    s = await connect_server(A, T)
    if not s:
        s = {'id': 'mcp_' + _s.token_hex(6), 'tenant_id': T, 'name': CONNECT_NAME, 'url': CONNECT_URL, 'auth': 'oauth', 'header': 'Authorization',
             'status': 'needs_auth', 'created_by': email, 'created': now_ms(), 'updated': now_ms()}
        if await MP.coll(A).find_one({'tenant_id': T, 'name': CONNECT_NAME}): s['name'] = CONNECT_NAME + '-' + _s.token_hex(2)
        await MP.coll(A).insert_one(dict(s))
    try: url = await MP.start_oauth(A, s, email)
    except MP.McpError as e: raise ComposioError(400, f'Composio sign-in: {e}') from None
    if s.get('error'): await MP.coll(A).update_one({'id': s['id']}, {'$unset': {'error': ''}, **({'$set': {'status': 'needs_auth'}} if s.get('status') == 'error' else {})})  # an earlier failure no longer shows
    return url


async def connect_off(A, T):
    s = await connect_server(A, T)
    if not s: return
    import mcp_pool as MP
    await MP.coll(A).delete_one({'id': s['id']})
    await A.db.staff_wiring.update_many({'tenant_id': T, 'brain.mcp': s['id']}, {'$pull': {'brain.mcp': s['id']}})
