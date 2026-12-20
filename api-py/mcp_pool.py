"""Workspace MCP pool: remote MCP servers a workspace connects once and switches on per agent (docs/agent-mcp.md).

A server has a name (its tools appear to the agent as mcp__<name>__<tool>), an https URL and an auth: none, token (sent in a header,
Authorization: Bearer <token> by default) or oauth (MCP authorization: protected-resource and authorization-server discovery,
dynamic client registration, authorization code with PKCE, refresh tokens). Secrets are stored encrypted (A.enc_key) and only
leave Palverse for the agent host, per turn, in the MCP config of the agents that use the server.
Each agent's choice is wire.brain.mcp (a list of server ids), like its tools."""
import asyncio, base64, datetime, hashlib, json, re, secrets, time, urllib.error, urllib.parse, urllib.request

NAME_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,29}$')
URL_RE = re.compile(r'^https://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/%-]*)?$')
HEADER_RE = re.compile(r'^[A-Za-z][A-Za-z0-9-]{1,39}$')
TOKEN_RE = re.compile(r'^[!-~]{1,4096}$')
MAX_SERVERS, STATE_TTL_S, HTTP_TIMEOUT = 30, 900, 20
UA = 'Palverse-MCP/1'


class McpError(ValueError): pass


def now_ms(): return int(time.time() * 1000)
def coll(A): return A.db.mcp_servers
def states(A): return A.db.mcp_oauth_states
def redirect_uri(A): return f'{A.BASE}/api/mcp/callback'  # always the public site: a local copy shares its database
def client_doc_url(A): return f'{A.BASE}/api/mcp/client.json'


def client_document(A):
    """Palverse's OAuth Client ID Metadata Document, served publicly at client_doc_url (app.py). A sign-in server that supports
    these documents (client_id_metadata_document_supported) takes this URL as the client_id and fetches it, so it can show
    "Palverse" as a client proven by palverse.io instead of an anonymous dynamic registration."""
    return {'client_id': client_doc_url(A), 'client_name': 'Palverse', 'client_uri': A.BASE, 'logo_uri': f'{A.BASE}/brand/palverse-logo-192.png',
            'redirect_uris': [redirect_uri(A)], 'grant_types': ['authorization_code', 'refresh_token'], 'response_types': ['code'],
            'token_endpoint_auth_method': 'none'}


# ---------------------------------------------------------------- HTTP helpers (blocking; run in a thread)
def http(method, url, body=None, headers=None, form=False):
    """-> (status, headers, bytes). JSON body by default, form-encoded with form=True."""
    data = None
    h = {'User-Agent': UA, 'Accept': 'application/json, text/event-stream', **(headers or {})}
    if body is not None:
        data = urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
        h['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
    rq = urllib.request.Request(url, data=data, method=method, headers=h)
    import netsafe  # the workspace chose this URL (or its server did, for sign-in): never into our own network
    try:
        with netsafe.urlopen(rq, timeout=HTTP_TIMEOUT) as r: return r.status, dict(r.headers), r.read(2_000_000)
    except netsafe.UnsafeURL as e: raise McpError(str(e)) from None
    except urllib.error.HTTPError as e: return e.code, dict(e.headers or {}), e.read(200_000)
    except (urllib.error.URLError, OSError, ValueError) as e: raise McpError(f'cannot reach the server ({getattr(e, "reason", e)})') from None


def hget(h, name): return next((v for k, v in (h or {}).items() if k.lower() == name.lower()), None)


def rpc_result(raw):
    """A JSON-RPC response sent as JSON or as server-sent events (streamable HTTP)."""
    text = raw.decode('utf-8', 'replace').strip()
    try:
        if text.startswith('{'): msgs = [json.loads(text)]
        else: msgs = [json.loads(l[5:].strip()) for l in text.splitlines() if l.startswith('data:') and l[5:].strip().startswith('{')]
    except ValueError: raise McpError('the server sent something that is not JSON-RPC') from None
    for m in msgs:
        if 'result' in m or 'error' in m: return m
    raise McpError('the server sent no JSON-RPC answer')


INIT = {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
        'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'Palverse', 'version': '1'}}}


def list_tools(url, headers):
    """initialize + tools/list -> [{name, description}] (raises McpError, or PermissionError on 401/403)."""
    code, h, raw = http('POST', url, INIT, headers)
    if code in (401, 403): raise PermissionError(hget(h, 'WWW-Authenticate') or '')
    if code >= 400: raise McpError(f'the server answered HTTP {code}')
    rpc_result(raw)
    sid = hget(h, 'Mcp-Session-Id')
    hh = {**headers, **({'Mcp-Session-Id': sid} if sid else {}), 'MCP-Protocol-Version': '2025-06-18'}
    http('POST', url, {'jsonrpc': '2.0', 'method': 'notifications/initialized'}, hh)
    tools, cursor = [], None
    for _ in range(10):
        code, _, raw = http('POST', url, {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', **({'params': {'cursor': cursor}} if cursor else {})}, hh)
        if code >= 400: raise McpError(f'tools/list answered HTTP {code}')
        r = rpc_result(raw)
        if 'error' in r: raise McpError(str(r['error'].get('message') or r['error'])[:200])
        tools += [{'name': str(t.get('name'))[:80], 'description': str(t.get('description') or '')[:240]} for t in r['result'].get('tools') or [] if isinstance(t, dict)]
        cursor = r['result'].get('nextCursor')
        if not cursor: break
    return tools[:200]


def get_json(url):
    try: code, _, raw = http('GET', url)
    except McpError: return None
    if code != 200: return None
    try: return json.loads(raw)
    except ValueError: return None


def discover(url, www_authenticate=''):
    """MCP authorization discovery -> authorization server metadata (+ the resource and scopes to ask for)."""
    u = urllib.parse.urlsplit(url); origin = f'{u.scheme}://{u.netloc}'
    m = re.search(r'resource_metadata="([^"]+)"', www_authenticate or '')
    prm = get_json(m[1]) if m and m[1].startswith('https://') else None
    for cand in ([] if prm else [f'{origin}/.well-known/oauth-protected-resource{u.path}', f'{origin}/.well-known/oauth-protected-resource']):
        prm = get_json(cand)
        if prm: break
    issuer = ((prm or {}).get('authorization_servers') or [origin])[0]
    i = urllib.parse.urlsplit(issuer); ipath = i.path.rstrip('/')
    meta = None
    for cand in (f'{i.scheme}://{i.netloc}/.well-known/oauth-authorization-server{ipath}', f'{i.scheme}://{i.netloc}/.well-known/openid-configuration{ipath}',
                 f'{issuer.rstrip("/")}/.well-known/openid-configuration'):
        meta = get_json(cand)
        if meta and meta.get('authorization_endpoint') and meta.get('token_endpoint'): break
        meta = None
    if not meta: raise McpError('this server does not publish OAuth details; use a token instead')
    scope = re.search(r'scope="([^"]+)"', www_authenticate or '')
    return {'authorization_endpoint': meta['authorization_endpoint'], 'token_endpoint': meta['token_endpoint'],
            'registration_endpoint': meta.get('registration_endpoint'), 'resource': (prm or {}).get('resource') or url,
            'cimd': meta.get('client_id_metadata_document_supported') is True,
            'scope': scope[1] if scope else ' '.join((prm or {}).get('scopes_supported') or meta.get('scopes_supported') or [])[:200]}


REG_V = 2  # 2: the registration carries Palverse's logo and website (2026-12-12); older registrations are redone once at the next Sign in


def register(reg_endpoint, doc):
    """Dynamic client registration with Palverse's details (name, logo, website, redirect URI from client_document)."""
    body = {k: doc[k] for k in ('client_name', 'client_uri', 'logo_uri', 'redirect_uris', 'grant_types', 'response_types', 'token_endpoint_auth_method')}
    for k in ('client_uri', 'logo_uri'):  # a self-hosted copy on http (localhost): servers want https for these, and they are only for show
        if not str(body.get(k) or '').startswith('https://'): body.pop(k, None)
    code, _, raw = http('POST', reg_endpoint, body)
    try: d = json.loads(raw)
    except ValueError: d = {}
    if code not in (200, 201) or not d.get('client_id'):
        why = str(d.get('error_description') or d.get('error') or '')[:200] if isinstance(d, dict) else ''
        raise McpError(f'the server refused to register Palverse (HTTP {code}' + (f': {why}' if why else '') + ')')
    return d['client_id'], d.get('client_secret')


def token_request(endpoint, body):
    code, _, raw = http('POST', endpoint, body, form=True)
    try: d = json.loads(raw)
    except ValueError: d = {}
    if code != 200 or not d.get('access_token'): raise McpError(f"sign-in failed: {d.get('error_description') or d.get('error') or f'HTTP {code}'}"[:200])
    return d


# ---------------------------------------------------------------- stored servers
def pub(s, used=()):
    o = s.get('oauth') or {}
    return {'id': s['id'], 'name': s['name'], 'url': s['url'], 'auth': s['auth'], 'header': s.get('header') or 'Authorization',
            'status': s.get('status'), 'error': s.get('error'), 'tools': s.get('tools') or [], 'agents': sorted(used),
            'signed_in': bool(o.get('access_enc')) if s['auth'] == 'oauth' else None, 'hint': s.get('hint'),
            'created_by': s.get('created_by'), 'updated': s.get('updated')}


def tokens(A, d, old=None):
    exp = d.get('expires_in')
    return {'access_enc': A.enc_key(d['access_token']), 'refresh_enc': A.enc_key(d['refresh_token']) if d.get('refresh_token') else (old or {}).get('refresh_enc'),
            'expires_at': now_ms() + int(exp) * 1000 if isinstance(exp, (int, float)) or str(exp or '').isdigit() else None}


async def headers_for(A, s):
    """Auth headers for a server, refreshing an OAuth token that is about to expire. None if it cannot be used now."""
    if s['auth'] == 'none': return {}
    if s['auth'] == 'token':
        tok = A.dec_key(s['secret_enc']) if s.get('secret_enc') else None
        if not tok: return None
        h = s.get('header') or 'Authorization'
        return {h: f'Bearer {tok}' if h.lower() == 'authorization' else tok}
    o = s.get('oauth') or {}
    if not o.get('access_enc'): return None
    if o.get('expires_at') and o['expires_at'] < now_ms() + 60000:
        if not o.get('refresh_enc'):
            await coll(A).update_one({'id': s['id']}, {'$set': {'status': 'needs_auth', 'error': 'the sign-in expired; sign in again'}}); return None
        body = {'grant_type': 'refresh_token', 'refresh_token': A.dec_key(o['refresh_enc']), 'client_id': o['client_id'], 'resource': o.get('resource') or s['url']}
        if o.get('client_secret_enc'): body['client_secret'] = A.dec_key(o['client_secret_enc'])
        try: d = await asyncio.to_thread(token_request, o['token_endpoint'], body)
        except McpError as e:
            await coll(A).update_one({'id': s['id']}, {'$set': {'status': 'needs_auth', 'error': f'{e}; sign in again'}}); return None
        o = {**o, **tokens(A, d, o)}
        await coll(A).update_one({'id': s['id']}, {'$set': {'oauth': o, 'status': 'ready', 'error': None, 'updated': now_ms()}})
    return {'Authorization': f'Bearer {A.dec_key(o["access_enc"])}'}


async def check(A, s):
    """Connect, list its tools and store the result (status ready / needs_auth / error)."""
    h = await headers_for(A, s)
    if h is None: upd = {'status': 'needs_auth', 'error': (await coll(A).find_one({'id': s['id']}) or s).get('error') or ('sign in to connect' if s['auth'] == 'oauth' else 'add the token')}
    else:
        try: upd = {'status': 'ready', 'error': None, 'tools': await asyncio.to_thread(list_tools, s['url'], h)}
        except PermissionError: upd = {'status': 'needs_auth', 'error': 'the server refused the credentials' if s['auth'] != 'none' else 'this server needs a token or OAuth'}
        except McpError as e: upd = {'status': 'error', 'error': str(e)[:200]}
    upd['checked'] = now_ms()
    await coll(A).update_one({'id': s['id']}, {'$set': upd})
    return {**(await coll(A).find_one({'id': s['id']}) or s), **upd}


async def start_oauth(A, s, email):
    """-> the URL to open in the browser to sign in. The first time (and once for servers set up before metadata documents),
    Palverse identifies itself with its client metadata document when the server supports it, else registers dynamically."""
    o = dict(s.get('oauth') or {})
    if not o.get('client_id') or not o.get('cimd_checked') or (not o.get('cimd') and o.get('reg') != REG_V):
        _, h, _ = await asyncio.to_thread(http, 'POST', s['url'], INIT)
        try: meta = await asyncio.to_thread(discover, s['url'], hget(h, 'WWW-Authenticate') or '')
        except McpError:
            if not o.get('client_id'): raise
            meta = None  # an older registration still works: keep it
        if meta and meta['cimd']:  # proven by palverse.io: no anonymous registration (and no secret)
            o = {**{k: v for k, v in o.items() if k != 'client_secret_enc'}, **meta, 'client_id': client_doc_url(A), 'cimd_checked': True}  # tokens kept until the new sign-in replaces them
        elif not o.get('client_id') or (meta and meta['registration_endpoint'] and o.get('reg') != REG_V):  # new, or registered without the logo
            if not meta['registration_endpoint']: raise McpError('this server does not let Palverse register for OAuth; use a token instead')
            cid, csec = await asyncio.to_thread(register, meta['registration_endpoint'], client_document(A))
            keep = {k: v for k, v in o.items() if k in ('access_enc', 'refresh_enc', 'expires_at')}  # signed in until the new sign-in replaces them
            o = {**keep, **meta, 'client_id': cid, 'cimd_checked': True, 'reg': REG_V, **({'client_secret_enc': A.enc_key(csec)} if csec else {})}
        else: o['cimd_checked'] = True; o['reg'] = REG_V
        await coll(A).update_one({'id': s['id']}, {'$set': {'oauth': o}})
    verifier, state = secrets.token_urlsafe(48), secrets.token_urlsafe(24)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    await states(A).insert_one({'state': state, 'tenant_id': s['tenant_id'], 'server': s['id'], 'verifier': verifier, 'email': email,
                                'expire_at': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=STATE_TTL_S)})
    q = {'response_type': 'code', 'client_id': o['client_id'], 'redirect_uri': redirect_uri(A), 'state': state, 'code_challenge': challenge,
         'code_challenge_method': 'S256', 'resource': o.get('resource') or s['url'], **({'scope': o['scope']} if o.get('scope') else {})}
    return o['authorization_endpoint'] + ('&' if '?' in o['authorization_endpoint'] else '?') + urllib.parse.urlencode(q)


def page(title, text, ok):
    color = '#2e7d4f' if ok else '#a33'
    esc = lambda v: str(v).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    return (f'<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>{esc(title)}</title>'
            f'<body style="font:16px system-ui;padding:40px;background:#0b1220;color:#eef"><h1 style="color:{color}">{esc(title)}</h1><p>{esc(text)}</p>'
            '<p>You can close this tab and go back to Palverse.</p><script>try{localStorage.setItem("pv-mcp-auth",Date.now())}catch(e){}'
            + ('setTimeout(function(){window.close()},1500)' if ok else '') + '</script></body>').encode()


async def callback(A, req):
    """GET /api/mcp/callback?code&state: no Palverse session needed; the one-time state binds the workspace and server."""
    q = dict(req.query_params); html = {'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store'}
    st = await states(A).find_one_and_delete({'state': q['state']}) if isinstance(q.get('state'), str) and q['state'] else None
    if not st: return A.send(400, page('Sign-in failed', 'This sign-in link expired or was already used. Start again from Palverse.', False), html)
    s = await coll(A).find_one({'id': st['server'], 'tenant_id': st['tenant_id']})
    if not s: return A.send(404, page('Sign-in failed', 'That MCP server was removed from the workspace.', False), html)
    if q.get('error') or not q.get('code'):
        return A.send(400, page('Sign-in cancelled', f"The server said: {str(q.get('error_description') or q.get('error') or 'no code')[:200]}", False), html)
    o = s.get('oauth') or {}
    body = {'grant_type': 'authorization_code', 'code': q['code'], 'redirect_uri': redirect_uri(A), 'client_id': o['client_id'],
            'code_verifier': st['verifier'], 'resource': o.get('resource') or s['url']}
    if o.get('client_secret_enc'): body['client_secret'] = A.dec_key(o['client_secret_enc'])
    try: d = await asyncio.to_thread(token_request, o['token_endpoint'], body)
    except McpError as e: return A.send(400, page('Sign-in failed', str(e), False), html)
    await coll(A).update_one({'id': s['id']}, {'$set': {'oauth': {**o, **tokens(A, d)}, 'status': 'ready', 'error': None, 'authorized_by': st['email'], 'updated': now_ms()}})
    s = await check(A, await coll(A).find_one({'id': s['id']}))
    ok = s['status'] == 'ready'
    return A.send(200, page(f'{s["name"]} connected' if ok else 'Signed in, but…', f'{len(s.get("tools") or [])} tools are available to the agents that use it.'
                            if ok else s.get('error') or 'the server could not be reached', ok), html)


# ---------------------------------------------------------------- settings API (owner/admin)
async def used_by(A, T):
    out = {}
    async for w in A.db.staff_wiring.find({'tenant_id': T, 'brain.mcp': {'$exists': True}}, {'staff': 1, 'brain.mcp': 1}):
        for i in (w.get('brain') or {}).get('mcp') or []: out.setdefault(i, []).append(w['staff'])
    return out


def secret_fields(A, body, keep=None):
    tok, header = body.get('token'), str(body.get('header') or 'Authorization').strip()
    if not HEADER_RE.match(header): raise McpError('header: a header name such as Authorization or X-API-Key')
    out = {'header': header}
    if tok:
        tok = str(tok).strip()
        if tok.lower().startswith('bearer ') and header.lower() == 'authorization': tok = tok[7:].strip()
        if not TOKEN_RE.match(tok): raise McpError('the token has spaces or unusual characters')
        out.update(secret_enc=A.enc_key(tok), hint='…' + tok[-4:])
    elif not keep or not keep.get('secret_enc'): raise McpError('paste the token')
    return out


async def pool_api(A, sub, method, body, T, email):
    """/api/wiring/_/mcp[/<id>[/auth|/test]]"""
    J = A.J
    m = re.fullmatch(r'/_/mcp(?:/(mcp_[0-9a-f]{12}))?(/auth|/test)?', sub)
    if not m or (m[2] and not m[1]): return J(404, {'error': 'Unknown MCP request.'})
    try:
        if method == 'GET' and not m[1]:
            used = await used_by(A, T)
            return J(200, {'servers': [pub(s, used.get(s['id'], [])) async for s in coll(A).find({'tenant_id': T}).sort('created', 1)]})
        if method == 'POST' and not m[1]:
            if await coll(A).count_documents({'tenant_id': T}) >= MAX_SERVERS: raise McpError(f'{MAX_SERVERS} MCP servers is the limit for a workspace')
            name, url, auth = str(body.get('name') or '').strip().lower(), str(body.get('url') or '').strip(), body.get('auth')
            if not NAME_RE.match(name): raise McpError('name: lowercase letters, digits and dashes (e.g. kymo)')
            if not URL_RE.match(url): raise McpError('URL: the https address of the MCP server')
            if auth not in ('none', 'token', 'oauth'): raise McpError('sign-in: none, token or OAuth')
            if await coll(A).find_one({'tenant_id': T, 'name': name}): raise McpError('another MCP server already has that name')
            s = {'id': 'mcp_' + secrets.token_hex(6), 'tenant_id': T, 'name': name, 'url': url, 'auth': auth, 'header': 'Authorization',
                 'status': 'needs_auth', 'created_by': email, 'created': now_ms(), 'updated': now_ms()}
            if auth == 'token' and not (body.get('later') and not body.get('token')): s.update(secret_fields(A, body))
            elif auth == 'token': s['error'] = 'waiting for the token (secure link)'  # an agent adds it; the token comes from the secure page
            await coll(A).insert_one(dict(s))
            if auth == 'oauth':
                try: return J(201, {'server': pub(s), 'authorize_url': await start_oauth(A, s, email)})
                except McpError as e:
                    await coll(A).update_one({'id': s['id']}, {'$set': {'status': 'error', 'error': str(e)}}); raise
            return J(201, {'server': pub(await check(A, s) if s.get('secret_enc') or auth == 'none' else s)})
        s = await coll(A).find_one({'tenant_id': T, 'id': m[1]})
        if not s: return J(404, {'error': 'That MCP server is not in this workspace.'})
        if m[2] == '/auth' and method == 'POST':
            if s['auth'] != 'oauth': raise McpError('this server uses a token, not OAuth')
            return J(200, {'authorize_url': await start_oauth(A, s, email)})
        if m[2] == '/test' and method == 'POST': return J(200, {'server': pub(await check(A, s), (await used_by(A, T)).get(s['id'], []))})
        if method == 'PUT' and not m[2]:
            if s['auth'] != 'token': raise McpError('only token servers take a token')
            await coll(A).update_one({'id': s['id']}, {'$set': {**secret_fields(A, {'token': body.get('token') or None, 'header': body.get('header', s.get('header'))}, keep=s),
                                                                'updated': now_ms()}})
            return J(200, {'server': pub(await check(A, await coll(A).find_one({'id': s['id']})))})
        if method == 'DELETE' and not m[2]:
            await coll(A).delete_one({'id': s['id']})
            await A.db.staff_wiring.update_many({'tenant_id': T, 'brain.mcp': s['id']}, {'$pull': {'brain.mcp': s['id']}})
            return J(200, {'deleted': s['id']})
        return J(405, {'error': 'Not allowed.'})
    except McpError as e: return J(400, {'error': str(e)})


async def agent_ids(A, ids, T):
    """Validate an agent's choice of servers (ids from its workspace pool)."""
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids): raise McpError('send a list of MCP server ids')
    known = {s['id'] async for s in coll(A).find({'tenant_id': T, 'id': {'$in': ids}}, {'id': 1})}
    if set(ids) - known: raise McpError('unknown MCP server')
    return sorted(set(ids))


async def session_servers(A, T, ids):
    """{name: {url, headers}} for this turn: the agent's servers that can be used now (fresh tokens)."""
    out = {}
    if not ids: return out
    async for s in coll(A).find({'tenant_id': T, 'id': {'$in': list(ids)}}):
        h = await headers_for(A, s)
        if h is not None: out[s['name']] = {'url': s['url'], **({'headers': h} if h else {})}
    return out


async def ensure_indexes(A):
    await coll(A).create_index('id', unique=True)
    await coll(A).create_index([('tenant_id', 1), ('name', 1)], unique=True)
    await states(A).create_index('state', unique=True)
    await states(A).create_index('expire_at', expireAfterSeconds=0)
