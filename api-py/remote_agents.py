"""Remote Agents (platform owner only): Chrome instances on the Selenium Grid and Claude Code sessions on the agent
host (agent-host). palverse.io only forwards allowed calls to the builder service (`/agents/*`, same bearer token
as the Website Builder) and adds the current workspace as `tenant`, so every instance started here is tagged with it.
Nothing is stored in Mongo; the service keeps the registry and the Claude logs."""
import asyncio, json, os, re
from urllib.parse import urlencode

BASE = '/api/ra'
SID, CID = r'[0-9a-f]{32}', r'ra_[0-9a-f]{12}'
ROUTES = [  # (method, sub-path regex, service timeout seconds)
    ('GET', r'', 20), ('GET', r'/chrome', 60), ('POST', r'/chrome', 200),
    ('POST', rf'/chrome/{SID}/open', 200), ('GET', rf'/chrome/{SID}/(?:screenshot|text)', 90),
    ('POST', rf'/chrome/{SID}/js', 90), ('DELETE', rf'/chrome/{SID}', 60),
    ('GET', r'/claude', 30), ('POST', r'/claude', 30), ('GET', rf'/claude/{CID}', 30),
    ('GET', r'/usage/(?:server|brain_[0-9a-f]{32})', 25),
    ('POST', rf'/claude/{CID}/(?:message|stop)', 30), ('DELETE', rf'/claude/{CID}', 30),
]


def config(A, filename='remote-agents.json'):
    """`<secrets>/remote-agents.json` {"url", "token"} points at another Remote Agents service (a local Remote Agents run (dev/remote_agents_dev.py)
    writes one for a local run); without it the builder service on the agent host is used."""
    try:
        with open(os.path.join(A.SEC, filename), encoding='utf-8') as f: cfg = json.load(f)
        if isinstance(cfg, dict) and cfg.get('url') and cfg.get('token'): return cfg
    except (OSError, ValueError): pass
    if filename == 'remote-agents.json' and os.environ.get('PV_AGENT_URL') and os.environ.get('PV_AGENT_TOKEN'):  # the bundle's agent container
        return {'url': os.environ['PV_AGENT_URL'], 'token': os.environ['PV_AGENT_TOKEN']}
    return None


async def remote(A, method, path, body=None, timeout=60):
    cfg = config(A, 'brain-agents.json') if path.startswith(('/brain-turns/', '/codex-login/', '/claude-login/')) else None
    cfg = cfg or config(A)
    if not cfg: return 503, {'error': 'The agent host is not configured.'}
    code, data, _ = await asyncio.to_thread(A._sbx, method, '/agents' + path, body, False, cfg, 'agent host', timeout)
    return code, data


async def session_brain(A, brain_id, body):
    """Run a Claude session as a brain-pool instance: its login (profile on the agent host, or its API key) and its tools."""
    if not isinstance(brain_id, str) or not re.fullmatch(r'brain_[0-9a-f]{32}', brain_id): raise ValueError('Unknown brain instance.')
    b = await A.db.staff_brains.find_one({'id': brain_id})
    if not b: raise ValueError('Unknown brain instance.')
    if b.get('local_device'): raise ValueError('Run this Brain through its workspace or an assigned agent.')
    if b.get('type') not in ('claude_code', 'codex', 'fireworks', 'api'): raise ValueError('Unsupported session brain.')
    out = {'brain': {'profile': b['id'], 'auth': b.get('auth', 'login'), 'tools': b.get('tools') or [], 'name': b.get('name', '')}}
    engine = api_engine(b) if b['type'] == 'api' else b['type']  # Direct API: Claude Code on an Anthropic key, Codex on an OpenAI key
    if engine in ('codex', 'fireworks'): out['brain']['type'] = engine  # Fireworks AI: Claude Code on Fireworks (agent host fireworks_env)
    if b.get('auth') == 'token':
        out['token'] = A.dec_key(b['token_enc']) if b.get('token_enc') else ''
        if not out['token']: raise ValueError('The saved API key of this brain instance could not be read.')
    if not body.get('model') and b.get('model'): out['model'] = api_model(b) if b['type'] == 'api' else b['model']
    return out


def api_engine(b):
    """The agent host engine a Direct API brain runs on: Codex for an OpenAI key, Claude Code for an Anthropic key."""
    return 'codex' if b.get('provider') == 'openai' else 'claude_code'


def api_model(b):
    """Its model as the engine names it: Claude Code takes opus / sonnet / haiku, Codex the OpenAI model name."""
    m = str(b.get('model') or '')
    if api_engine(b) == 'codex': return m
    return next((k for k in ('opus', 'sonnet', 'haiku') if k in m), '')


CHAT_ID = re.compile(r'chat_([0-9a-f]{24})')


async def codex_wires(A):
    """{wiring id: (tenant, staff, brain name)} for agents whose brain is Codex (one-off turns: no sessions on the agent host)."""
    pool = {b['id']: b.get('name') or 'Codex' async for b in A.db.staff_brains.find({'type': 'codex'}, {'id': 1, 'name': 1})}
    out = {}
    async for w in A.db.staff_wiring.find({'$or': [{'brain.ref': {'$in': sorted(pool)}}, {'brain.type': 'codex'}]}, {'id': 1, 'tenant_id': 1, 'staff': 1, 'brain': 1}):
        out[w['id']] = (w['tenant_id'], w['staff'], pool.get((w.get('brain') or {}).get('ref')) or 'Codex')
    return out


async def chats_api(A, req, sub, only=None):
    """/chats: Codex agents' chats, from the chat history Palverse keeps (staff_convos.log, the last LOG_KEEP messages), listed
    with the Claude sessions. ?since=&until= (Unix seconds) on the last message. /chats/chat_<id>: that chat's messages.
    only: one workspace's chats (Sessions, ws_api)."""
    from bson import ObjectId
    wires, names = await codex_wires(A), {b['id']: (b.get('staffList') or [{}])[0].get('name') or b.get('name') or b['id'] for b in A.BOTS}
    tname = lambda ids: A.db.tenants.find({'id': {'$in': sorted(ids)}}, {'id': 1, 'name': 1})
    def row(c):
        t, staff, brain = wires[c['wid']]
        log = c.get('log') or []
        who = (c.get('user') or {}).get('name') if isinstance(c.get('user'), dict) else c.get('user')
        return {'id': 'chat_' + str(c['_id']), 'kind': 'chat', 'tenant': t, 'agent': staff, 'agent_name': names.get(staff) or 'Removed agent', 'brain_name': brain,
                'title': f"Telegram chat · {c.get('title') or who or c.get('chat_id')}", 'status': 'running' if c.get('busy') else 'idle',
                'turns': sum(1 for m in log if m.get('r') == 'user'), 'updated': (c.get('last_at') or 0) / 1000}
    if only: wires = {k: v for k, v in wires.items() if v[0] == only}
    m = CHAT_ID.fullmatch(sub[len('/chats/'):]) if sub.startswith('/chats/') else None
    if m:
        c = await A.db.staff_convos.find_one({'_id': ObjectId(m[1])})
        if not c or c.get('wid') not in wires: return A.J(404, {'error': 'Chat not found.'})
        r = row(c); r['tenant_name'] = ((await A.db.tenants.find_one({'id': r['tenant']}, {'name': 1})) or {}).get('name') or r['tenant']
        return A.J(200, {'chat': r, 'messages': [{'role': x.get('r'), 'by': x.get('by') or '', 'text': x.get('t') or '', 'ts': (x.get('ts') or 0) / 1000}
                                                 for x in c.get('log') or []]})
    if sub != '/chats': return A.J(404, {'error': 'Not found.'})
    q = {'wid': {'$in': sorted(wires)}, 'state.session': None}
    try:
        rng = {**({'$gte': float(req.query_params['since']) * 1000} if req.query_params.get('since') else {}),
               **({'$lt': float(req.query_params['until']) * 1000} if req.query_params.get('until') else {})}
    except ValueError: return A.J(400, {'error': 'Invalid date range.'})
    if rng: q['last_at'] = rng
    rows = [row(c) async for c in A.db.staff_convos.find(q, {'state': 0}).sort('last_at', -1).limit(300)]
    if only: rows = [r for r in rows if r['agent'] in names]  # a workspace's Sessions: only the agents it has now
    tn = {t['id']: t.get('name') or t['id'] async for t in tname({r['tenant'] for r in rows})}
    for r in rows: r['tenant_name'] = tn.get(r['tenant'], r['tenant'])
    return A.J(200, {'chats': rows})


WBASE = '/api/sessions'


async def ws_api(A, req, path, method, email, tenant, role):
    """Agents → Sessions (workspace owner/admin): Remote Agents' agent sessions, only this workspace's, without Chrome or the host's
    details. The same paths under /api/sessions: '' (slots), /claude (list, start as an agent), /claude/<id> (+ /message, /stop,
    DELETE), /chats (Codex agents' chats). A session of another workspace is not found."""
    if role not in ('owner', 'admin') and email != A.OWNER_EMAIL: return A.J(403, {'error': 'Sessions are for the workspace owner and admins.'})
    sub = path[len(WBASE):]
    if not config(A):  # no agent host: nothing to list yet
        return A.J(200, {'configured': False, 'sessions': [], 'chats': [], 'host': [], 'max_running': 0})
    if method == 'GET' and sub == '':
        code, d = await remote(A, 'GET', '/status', timeout=20)
        c = (d or {}).get('claude') or {}
        return A.J(200, {'configured': code == 200, 'tenant': tenant, 'claude': {k: c[k] for k in ('installed', 'running', 'max_running') if k in c}})
    if method == 'GET' and (sub == '/chats' or sub.startswith('/chats/')): return await chats_api(A, req, sub, only=tenant)
    if method == 'GET' and sub == '/claude':
        q = {k: req.query_params[k] for k in ('since', 'until', 'limit') if re.fullmatch(r'\d{1,13}', req.query_params.get(k) or '')}
        q['limit'] = '500'  # filtered here: ask for enough
        code, data = await remote(A, 'GET', '/claude?' + urlencode(q), None, 30)
        if code != 200: return A.J(code, data)
        names = {b['id']: (b.get('staffList') or [{}])[0].get('name') or b.get('name') or b['id'] for b in A.tbots(tenant)}
        rows = [s | {'agent_name': names[s['agent']]} for s in data.get('sessions') or [] if s.get('tenant') == tenant and s.get('agent') in names]  # only the agents it has now (a removed agent's sessions are not listed)
        return A.J(200, {'sessions': rows, 'host': [], 'max_running': data.get('max_running')})
    if method == 'POST' and sub == '/claude':  # a new session as one of this workspace's agents (never the host's own login)
        body = await A.jbody(req, 20000)
        if not isinstance(body, dict) or not isinstance(body.get('staff'), str) or A.BOT_T.get(body['staff']) != tenant:
            return A.J(400, {'error': 'Choose one of your agents.'})
        import staff_wiring as SW
        out = {'prompt': str(body.get('prompt') or ''), 'tenant': tenant}
        try: out.update(await SW.agent_session(A, tenant, body['staff']))
        except ValueError as e: return A.J(400, {'error': str(e)})
        if isinstance(body.get('model'), str) and body['model']: out['model'] = body['model']
        code, data = await remote(A, 'POST', '/claude', out, 30)
        return A.J(code, data)
    m = re.fullmatch(rf'/claude/({CID})(?:/(?:message|stop))?', sub)
    if not m or (method, bool(sub.endswith(('/message', '/stop')))) not in (('GET', False), ('DELETE', False), ('POST', True)):
        return A.J(404, {'error': 'Not found.'})
    code, s = await remote(A, 'GET', f'/claude/{m[1]}?after=999999', None, 30)
    if code != 200 or ((s or {}).get('session') or {}).get('tenant') != tenant: return A.J(404, {'error': 'Session not found.'})
    return await routed(A, req, sub, method, tenant)


async def system_api(A, req, path, method, email, tenant, role):
    """The menu's System status (owner/admin): GET /api/system {version, edition, database, gateway {configured, running, error,
    claude_installed, running_total, max_running}, sessions (this workspace's running), restartable}; POST /api/system/restart-gateway:
    the bundle's agent restarts itself (sitebuilder/service/agent_host.py; Docker starts it again)."""
    if role not in ('owner', 'admin') and email != A.OWNER_EMAIL: return A.J(403, {'error': 'System status is for the workspace owner and admins.'})
    sub, cfg = path[len('/api/system'):], config(A)
    async def restartable():
        if not cfg or not (A.SELF_HOSTED or email == A.OWNER_EMAIL): return False  # a shared agent host is restarted by its operator
        code, d = await remote(A, 'GET', '/self', None, 5)
        return code == 200 and bool((d or {}).get('restart'))
    if sub == '/restart-gateway' and method == 'POST':
        if not await restartable(): return A.J(409, {'error': 'This gateway cannot be restarted from here.'})
        code, d = await remote(A, 'POST', '/restart', {}, 10)
        return A.J(202 if code < 300 else code, d if code >= 300 else {'ok': True})
    if sub or method != 'GET': return A.J(404, {'error': 'Not found.'})
    gw, sessions = {'configured': bool(cfg)}, 0
    if cfg:
        code, d = await remote(A, 'GET', '/status', None, 10); c = (d or {}).get('claude') or {}
        gw.update(running=code == 200, error=None if code == 200 else (d or {}).get('error'), claude_installed=c.get('installed'),
                  running_total=c.get('running'), max_running=c.get('max_running'))
        if code == 200:
            code2, ls = await remote(A, 'GET', '/claude?limit=200', None, 15)
            if code2 == 200: sessions = sum(1 for s in ls.get('sessions') or [] if s.get('tenant') == tenant and s.get('status') == 'running')
    try: await A.db.command('ping'); database = True
    except Exception: database = False
    return A.J(200, {'version': A.VERSION, 'edition': 'self' if A.SELF_HOSTED else 'cloud', 'database': database, 'gateway': gw,
                     'sessions': sessions, 'restartable': await restartable() if gw.get('running') else False})


async def api(A, req, path, method, email, tenant, role):
    if email != A.OWNER_EMAIL: return A.J(403, {'error': 'Remote Agents is for the platform owner only.'})
    return await routed(A, req, path[len(BASE):], method, tenant)


async def routed(A, req, sub, method, tenant):
    """One allowed call to the agent host's /agents routes, for this workspace (tenant)."""
    if method == 'GET' and (sub == '/chats' or sub.startswith('/chats/')): return await chats_api(A, req, sub)
    route = next((r for r in ROUTES if r[0] == method and re.fullmatch(r[1], sub)), None)
    if not route: return A.J(404, {'error': 'Not found.'})
    if sub.startswith('/usage/'):
        if not config(A): return A.J(200, {'usage': {}, 'configured': False})  # no agent host (a new install): nothing to show, not an error
        profile = sub.rsplit('/', 1)[1]
        body = {'tenant': tenant}
        if profile != 'server':
            brain = await A.db.staff_brains.find_one({'id': profile, 'type': 'claude_code'})
            if not brain: return A.J(404, {'error': 'Claude profile not found.'})
            if brain.get('auth') == 'token': return A.J(200, {'usage': {}})
            body['brain'] = {'profile': profile, 'auth': brain.get('auth', 'login')}
        code, data = await remote(A, 'POST', '/usage', body, route[2])
        return A.J(code, data)
    if sub == '':
        details = req.query_params.get('details') == '1'
        code, data = await remote(A, 'GET', '/status' + ('?details=1' if details else ''), timeout=60 if details else route[2])
        out = {'configured': code == 200, 'tenant': tenant, **(data if code == 200 else {'error': data.get('error')})}
        if details:  # which agent service this Palverse talks to (never the token)
            cfg = config(A) or {}
            out['service'] = {'url': cfg.get('url', ''), 'source': f'{A.SEC}/remote-agents.json or PV_AGENT_URL', 'path': '/agents',
                              'auth': 'bearer token', 'reachable': code == 200}
        return A.J(200, out)
    body = None
    if method == 'POST':
        body = await A.jbody(req, 20000)
        if body is None: body = {}
        if not isinstance(body, dict): return A.J(400, {'error': 'Invalid request.'})
        body = {**body, 'tenant': tenant}
        body.pop('brain', None); body.pop('token', None)  # only this server fills these in, from the brain pool
        try:
            if sub == '/claude' and body.get('staff'):  # as an agent of this workspace: its brain, tools and workspace
                import staff_wiring as SW
                staff = str(body.pop('staff'))
                if A.BOT_T.get(staff) != tenant: raise ValueError('Unknown agent in this workspace.')
                model = body.get('model')
                body.update(await SW.agent_session(A, tenant, staff))
                if model: body['model'] = model
            elif sub == '/claude' and body.get('brain_id'):
                body.update(await session_brain(A, body.pop('brain_id'), body))
            elif re.fullmatch(rf'/claude/{CID}/message', sub):
                code, s = await remote(A, 'GET', sub.rsplit('/', 1)[0] + '?after=999999', None, 30)
                row = ((s or {}).get('session') or {}) if code == 200 else {}
                spec = json.loads(row.get('brain') or 'null')
                if row.get('agent') and row.get('tenant') == tenant:  # an agent's session: fresh skill tokens and MCP servers for this turn
                    import staff_wiring as SW
                    if (spec or {}).get('type') == 'codex':
                        body.update(await SW.agent_session(A, tenant, row['agent']))
                    else:
                        try: fresh = await SW.agent_session(A, tenant, row['agent'])
                        except ValueError: fresh = {}
                        body.update({k: fresh[k] for k in ('skill_env', 'mcp_servers') if k in fresh})
                if spec and spec.get('auth') == 'token' and 'brain' not in body:  # API-key instances: the key is sent with every turn, never stored there
                    body.update(await session_brain(A, spec['profile'], body))
        except ValueError as e:
            return A.J(400, {'error': str(e)})
        body.pop('brain_id', None)
    if method == 'GET' and sub == '/claude':  # the list: newest activity first, optionally only that last changed in [since, until)
        q = {k: req.query_params[k] for k in ('since', 'until', 'limit') if re.fullmatch(r'\d{1,13}', req.query_params.get(k) or '')}
        if q: sub += '?' + urlencode(q)
    if method == 'GET' and sub == '/chrome':  # details=0: Grid status only, so listing never keeps idle instances alive
        sub += '?' + urlencode({'details': 0 if req.query_params.get('details') == '0' else 1})
    if method == 'GET' and re.fullmatch(rf'/claude/{CID}', sub):
        try: after = max(0, int(req.query_params.get('after', '0')))
        except ValueError: return A.J(400, {'error': 'Invalid position.'})
        sub += '?' + urlencode({'after': after})
    code, data = await remote(A, method, sub, body, route[2])
    if method == 'GET' and sub.split('?')[0] == '/claude' and code == 200:  # each agent's name (Alex), in every workspace
        names = {b['id']: (b.get('staffList') or [{}])[0].get('name') or b.get('name') or b['id'] for b in A.BOTS}
        tnames = {t['id']: t.get('name') or t['id'] async for t in A.db.tenants.find({'id': {'$in': sorted({s.get('tenant') for s in data.get('sessions') or [] if s.get('tenant')})}}, {'id': 1, 'name': 1})}
        for s in data.get('sessions') or []:
            if s.get('agent') in names: s['agent_name'] = names[s['agent']]
            if s.get('tenant') in tnames: s['tenant_name'] = tnames[s['tenant']]  # the workspace's name, for the filter
    return A.J(code, data)
