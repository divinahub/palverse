"""Getting started: the checklist a new workspace owner sees until Palverse works end to end (frontend/src/onboarding.js).

Steps: 1 account (done by setup), 2 connect an AI (one API key -> a Direct API brain in the Brain Pool, checked, given to every agent
that has no brain), 3 say hello to an agent (a first reply in the app), then optional extras (a Telegram bot, a teammate, Google sign-in,
Claude Code / Codex brains for tools). Every change goes through Agent Settings' own routes (same rules and checks).
/api/onboarding GET · /api/onboarding/brain POST {provider, key, model?} · /api/onboarding/hello POST · /api/onboarding/dismiss POST"""
import json


class _Req:
    def __init__(self, body): self._b = json.dumps(body).encode() if body is not None else b''; self.headers = {}; self.query_params = {}
    async def stream(self): yield self._b


async def wiring(A, T, email, role, path, method, body=None):
    """An Agent Settings request (staff_wiring.settings) as this person. -> (status, json)."""
    import staff_wiring as SW
    if method != 'GET' and (path.startswith(SW.POOL) or path.endswith('/brain')):
        async with SW.BRAIN_SETTINGS: r = await SW.settings(A, _Req(body), path, method, email, T, role)
    else: r = await SW.settings(A, _Req(body), path, method, email, T, role)
    try: return r.status_code, json.loads(r.body or b'{}')
    except ValueError: return r.status_code, {}


async def state(A, T, email, role):
    import staff_wiring as SW
    ten = await A.TEN.find_one({'id': T}) or {}
    ob = ten.get('onboarding') or {}
    agents = [b['id'] for b in A.tbots(T)]
    if not agents:  # e.g. the platform console: point to the person's workspace that still needs setting up
        async for m in A.MEM.find({'email': email, 'status': 'active', 'role': {'$in': ['owner', 'admin']}, 'tenant_id': {'$ne': T}}):
            if A.tbots(m['tenant_id']) and (await state(A, m['tenant_id'], email, m['role']))['show']:
                t = await A.TEN.find_one({'id': m['tenant_id']}, {'name': 1}) or {}
                return {'show': True, 'switch_to': {'id': m['tenant_id'], 'name': t.get('name') or m['tenant_id']},
                        'steps': [], 'extras': [], 'agents': [], 'providers': []}
    wires = {w['staff']: w async for w in SW.W(A).find({'tenant_id': T})}
    refs = {(w.get('brain') or {}).get('ref') for w in wires.values() if (w.get('brain') or {}).get('ref')}
    working = [b async for b in SW.P(A).find({'id': {'$in': sorted(refs)}}) if SW.pool_public(A, b)['status'] == 'working'] if refs else []
    with_brain = [s for s in agents if (wires.get(s, {}).get('brain') or {}).get('ref') in {b['id'] for b in working}]
    members = await A.MEM.count_documents({'tenant_id': T})
    pool = [{'id': x['id'], 'name': x.get('name') or x['id'], 'type': x['type']} async for x in SW.P(A).find({'$or': [{'tenant_id': T}, {'shared_with': T}]})
            if SW.pool_public(A, x)['status'] == 'working']  # brains already in the Brain Pool that work: one click to use
    import remote_agents as RAG
    agent_host = bool(RAG.config(A))  # Claude Code / Codex / Fireworks brains run there
    import direct_brain as DB
    steps = [
        {'id': 'account', 'title': 'Create your account', 'done': True},
        {'id': 'brain', 'title': 'Connect an AI', 'done': bool(with_brain),
         'detail': f'{len(with_brain)} of {len(agents)} agents can answer' if with_brain else 'Add one brain and every agent can answer.'},
        {'id': 'hello', 'title': 'Say hello to your team', 'done': bool(ob.get('hello_at'))},
    ]
    extras = [
        {'id': 'telegram', 'title': 'Talk to an agent in Telegram', 'done': any((w.get('channel') or {}).get('type') for w in wires.values()),
         'detail': 'Agent Settings → Channel: paste a bot token from @BotFather (needs Palverse on a public https address).'},
        {'id': 'team', 'title': 'Invite a teammate', 'done': members > 1, 'detail': 'Members: invite by email; send them the link it gives you.'},
        {'id': 'tools', 'title': 'Give agents tools (email, browser, files)', 'done': any(b.get('type') in ('claude_code', 'codex') for b in working),
         'detail': 'Add a Claude Code or Codex brain in the Brain Pool (needs the agent host, see docs/self-hosting.md).'},
    ]
    boss = next((b['id'] for b in A.tbots(T) if b.get('default')), agents[0] if agents else None)
    g = await guide(A, T, email, ob, boss, wires, {b['id'] for b in working}, pool, agent_host) if agents else None
    return {'show': role in ('owner', 'admin') and bool(agents) and not ob.get('dismissed') and not all(s['done'] for s in steps),  # a workspace with agents (not the console)
            'guide': g, 'steps': steps, 'extras': extras, 'agents': [{'id': s, 'name': SW.agent_name(A, s)} for s in agents], 'pool': pool, 'agent_host': agent_host,
            'providers': [{'id': k, 'label': v['label'], 'models': v['models'], 'key_url': v['key_url']} for k, v in DB.PROVIDERS.items()]}


# ---------------------------------------------------------------- the step-by-step guide (☰ menu → Settings → Onboarding)
# 1 character (the boss's name) -> 2 its first brain -> 3 a tool (one offered: Google Drive through Composio on palverse.io, the browser self-hosted) -> 4 a first task done in Chat.
# Each step opens only when the one before is done. An app that is not connected yet: Continue answers its sign-in link (composio.link).
DRIVE, DRIVE_NAME = 'googledrive', 'Google Drive'  # the first tool offered (Composio's Google Drive app)
DRIVE_TASK = ('List the 5 files I changed most recently in my Google Drive. For each one give its name, what kind of file it is, '
              'when it was last changed and its link, and point out any that are shared with people outside my company. '
              'If Google Drive is not connected yet, send me the link to connect it.')
# A first task for each tool (2026-12-22): read-only (nothing sent, changed or deleted), done in one reply, about the person's own
# data, and ending in one small useful finding. Apps by their name in composio.CATALOG (an app has several slugs); each app task
# ends with the sign-in line (connect()).
FILES = 'List the 5 files I changed most recently in my {app}. For each one give its name, what kind of file it is, when it was last changed and its link.'
MAIL = 'Read my 10 latest emails in {app} and list the ones that need a reply from me, each with one line on what is being asked.'
CAMPAIGNS = 'Show my last 3 email campaigns in {app} with their open and click rates, and tell me which one did best.'
PAGES = 'List my 5 most recently updated {app} pages or notes with a one-line summary of each.'
CHAT = 'Summarize the latest messages in my most active {app} channel.'
CALENDAR = 'What is on my {app} in the next 7 days? List it by day and flag any meetings that overlap.'
PROJECTS = 'List the {app} tasks assigned to me that are due this week or overdue, most urgent first.'
SOCIAL = 'Show my last 5 {app} posts with their likes and comments, and tell me which one did best.'
CODE = 'List my {app} repositories with the most recent activity, and any pull or merge requests waiting for my review.'
CRM = 'List my 5 newest {app} contacts or deals, with their stage.'
APP_TASKS = {
    'Gmail': MAIL, 'Outlook': MAIL, 'Brevo': CAMPAIGNS, 'SendGrid': CAMPAIGNS,
    'Google Drive': DRIVE_TASK, 'Dropbox': FILES, 'OneDrive': FILES, 'Box': FILES,
    'Google Sheets': 'Find my most recently edited Google Sheets spreadsheet and summarize what it tracks in 3 bullet points.',
    'Google Docs': 'Find my most recently edited Google Docs document and give me a 5-line summary of it.',
    'Google Slides': 'Find my most recent Google Slides presentation and list its slide titles.',
    'Notion': PAGES, 'Confluence': PAGES, 'Evernote': PAGES,
    'Airtable': 'List my Airtable bases and their tables, then for the biggest table tell me how many records it has and what its columns track.',
    'Slack': 'Summarize what happened in my 3 busiest Slack channels in the last 24 hours.', 'Discord': CHAT, 'Microsoft Teams': CHAT,
    'Telegram': CHAT,
    'Google Calendar': CALENDAR, 'Outlook Calendar': CALENDAR,
    'Calendly': 'List my upcoming Calendly bookings this week, and my event types with their links.',
    'Trello': PROJECTS, 'Asana': PROJECTS, 'ClickUp': PROJECTS, 'Linear': PROJECTS, 'Jira': PROJECTS,
    'Facebook': SOCIAL, 'Instagram': SOCIAL, 'LinkedIn': SOCIAL, 'X': SOCIAL,
    'YouTube': 'Show my last 5 YouTube videos with their views, and tell me which one is doing best.',
    'Buffer': 'Show my next 5 scheduled Buffer posts by channel, and tell me which channel has nothing scheduled this week.',
    'GitHub': CODE, 'GitLab': CODE,
    'Supabase': 'List the tables in my Supabase database with how many rows each has, and name the 3 that grew the most in the last 7 days (if they have a created-at column).',
    'Stripe': 'Total my Stripe revenue for the last 7 days and list my 5 latest payments.',
    'Shopify': 'Show my Shopify orders from the last 7 days: how many, total sales, and the best-selling product.',
    'HubSpot': CRM, 'Salesforce': CRM,
}
TASKS = {  # tools that are not Composio apps, by id
    'browser': ("Open my company's website (if you don't know it, use https://palverse.io), take a screenshot and send it to me here, "
                'then give me 3 quick fixes that would make its home page clearer.'),
    'composio-connect': ('Check which apps I have connected in Composio, then pick the most useful one and show me one useful thing from it '
                         '(for example the emails that need a reply, or this week\'s calendar).'),
}
ID_NAMES = {'googledrive': 'Google Drive', 'google_drive': 'Google Drive', 'gmail': 'Gmail', 'outlook': 'Outlook', 'googlecalendar': 'Google Calendar',
            'slack': 'Slack', 'notion': 'Notion', 'github': 'GitHub', 'airtable': 'Airtable', 'supabase': 'Supabase', 'buffer': 'Buffer'}  # an id without its name


def connect(name): return f' If {name} is not connected yet, send me the link to connect it.'


def task_for(tool, name):
    if tool in TASKS: return TASKS[tool]
    app = name if name in APP_TASKS else ID_NAMES.get(tool)
    if app == DRIVE_NAME: return DRIVE_TASK  # Composio's slug for it, whatever it is
    if app: return APP_TASKS[app].format(app=app) + connect(app)
    return (f'Use {name} to show me my 5 most recent items, with a one-line summary of each, and tell me one thing worth my attention.'
            + connect(name))


def owner_of(bots):
    """The workspace's Business Owner: the agent marked default, else Alex ('brain'); None when it has neither."""
    return next((x for x in bots if x.get('default')), None) or next((x for x in bots if x['id'] == 'brain'), None)


async def guide(A, T, email, ob, boss, wires, working_ids, pool=(), agent_host=True):
    """The guide's four steps, in order; open = the first one not done."""
    import staff_wiring as SW, tool_accounts as TA
    b = next((x for x in A.tbots(T) if x['id'] == boss), {}) if boss else {}
    person = (b.get('staffList') or [{}])[0].get('name') or 'Alex'
    w = wires.get(boss) or {}
    brain = (w.get('brain') or {}).get('ref') in working_ids
    # Google Drive first: connected (ready), its sign-in link on Continue (the workspace's Composio key), or Composio to connect first (needs)
    drive = {'id': DRIVE, 'name': DRIVE_NAME, 'kind': 'app', 'ready': False, 'needs': 'composio'}
    tools = [drive, {'id': 'browser', 'name': 'Browser', 'kind': 'skill', 'ready': True}]  # the browser: every boss has it (staff_wiring.BOSS_ON)
    try:
        import composio as CP
        ok = {t: bool(await TA.tacc(A).find_one({'tenant_id': T, 'tool': t}, {'_id': 1})) for t in ('airtable', 'supabase', 'buffer', 'composio')}  # connected accounts (workspace_ok needs Video Maker)
        tools += [{'id': t, 'name': t.capitalize(), 'kind': 'skill', 'ready': True} for t in ('airtable', 'supabase', 'buffer') if ok.get(t)]
        cs = CP.connect_pub(await CP.connect_server(A, T))
        if ok.get('composio'):
            cat = await CP.catalog(A, T); cat = cat if isinstance(cat, list) else (cat or {}).get('groups', [])  # catalog() gives the groups
            names = {a['slug']: a['name'] for g in cat for a in g['apps'] if a.get('slug')}
            drive['id'] = next((sl for sl, n in names.items() if n == DRIVE_NAME), DRIVE)  # Composio's slug for Google Drive
            live = [x['toolkit'] for x in await CP.accounts(A, T) if x.get('status') == 'ACTIVE' and x.get('toolkit')]
            drive.update(ready=drive['id'] in live, needs=None)
            tools += [{'id': x, 'name': names.get(x, x), 'kind': 'app', 'ready': True} for x in dict.fromkeys(live) if x != drive['id']]
        elif cs and cs['signed_in']:  # Sign in with Composio only: Drive through the Composio Connect server (it asks for Drive's sign-in in chat)
            drive.update(kind='mcp', mcp=cs['id'], ready=True, needs=None)
        if cs and cs['signed_in']: tools.append({'id': 'composio-connect', 'name': 'Composio apps', 'kind': 'mcp', 'mcp': cs['id'], 'ready': True})  # Sign in with Composio
    except Exception as e: print('onboarding tools', T, type(e).__name__, flush=True)
    tool = ob.get('tool'); tname = next((x['name'] for x in tools if x['id'] == tool), tool or '')
    task_done = False
    if ob.get('task_at') and w.get('id'):
        conv = await SW.C(A).find_one({'wid': w['id'], 'chat_id': 'app:' + (email or '')}, {'app_log': 1}) or {}
        task_done = any(x.get('r') == 'out' and (x.get('ts') or 0) >= ob['task_at'] for x in conv.get('app_log') or [])
    steps = [{'id': 'character', 'title': 'Name your boss', 'done': bool(ob.get('character_at'))},
             {'id': 'brain', 'title': 'First brain', 'done': brain},
             {'id': 'tools', 'title': 'Tools', 'done': bool(tool)},
             {'id': 'task', 'title': 'First task', 'done': task_done}]
    for i, x in enumerate(steps): x['open'] = not x['done'] and all(y['done'] for y in steps[:i])
    ref = (w.get('brain') or {}).get('ref')
    brains = [b for b in pool if b['type'] in ('claude_code', 'codex', 'fireworks', 'api')]  # working brains the boss can use: Confirm gives it to the boss
    fw, owner = SW.BRAINS['fireworks'], email == A.OWNER_EMAIL  # Open-source models (Fireworks AI): a key, as Agent Settings allows it
    tp = None if owner else await SW.tperm(A, T)
    open_models = {'allowed': SW.can(tp, 'brains', 'pool') and SW.key_brain_ok('fireworks', owner), 'model_groups': fw.model_groups(),
                   'default_model': fw.DEFAULT, 'key_url': 'https://fireworks.ai/account/api-keys'}
    existing = [{'id': x['id'], 'name': x.get('name') or x['id'], 'type': x['type'], 'status': SW.pool_public(A, x)['status']}  # set up already, signed in or not
                async for x in SW.P(A).find({'tenant_id': T, 'local_device': {'$ne': True}, 'type': {'$in': ['claude_code', 'codex']}})]
    ch = SW.view(A, w).get('channel') if w.get('id') else None  # after the guide: Telegram for the boss (the congratulations popup)
    linked = await SW.C(A).count_documents({'wid': w['id'], 'chat_id': {'$not': {'$regex': '^app:'}}}) if w.get('id') else 0
    telegram = {'bot': ch.get('bot_username'), 'link': ch.get('link') or '', 'linked': bool(linked)} if ch and ch.get('type') == 'telegram_bot' else None
    # suggest: the one tool offered (self-hosted the browser, palverse.io Google Drive); tools keeps them all for apps connected later
    # no Business Owner (e.g. it was never seeded): step 1 lets the person choose which agent becomes it
    team = [x for x in A.tbots(T) if x.get('staffList')] or A.tbots(T)
    owner = None if owner_of(A.tbots(T)) else [{'id': x['id'], 'name': (x.get('staffList') or [{}])[0].get('name') or x.get('name') or x['id'],
                                                 'role': x.get('name') or ''} for x in team]
    return {'steps': steps, 'done': all(x['done'] for x in steps), 'boss': boss, 'name': person, 'agent_host': agent_host, 'choose_owner': owner,
            'celebrated': bool(ob.get('celebrated_at')), 'telegram': telegram, 'hidden': bool(ob.get('hidden')),  # hidden: no popup on each visit (Reset shows it again)
            'brains': brains, 'existing': existing, 'open_models': open_models, 'brain_name': next((b['name'] for b in pool if b['id'] == ref), '') if brain else '',
            'tools': tools, 'suggest': 'browser' if getattr(A, 'SELF_HOSTED', False) else drive['id'], 'tool': tool, 'tool_name': tname, 'task': task_for(tool, tname) if tool else '', 'task_sent': bool(ob.get('task_at'))}


async def set_character(A, T, email, role, o):
    """Step 1: the boss's name; in a workspace with no Business Owner, also which agent becomes it (agent)."""
    name = ' '.join(str(o.get('name') or '').split())[:40]
    if not name: return 400, {'error': 'Enter a name for your AI boss.'}
    bots = A.tbots(T)
    b = owner_of(bots)
    if not b:  # no Business Owner yet: the agent they chose becomes it
        b = next((x for x in bots if x['id'] == o.get('agent')), None) if o.get('agent') else None
        if not b: return 409, {'error': 'This workspace has no Business Owner yet: choose the agent who runs your AI team.', 'choose_owner': True}
        await A.make_boss(b, T)
    r = await A.rename_bot(b, T, staff=name)
    if r.status_code >= 400: return r.status_code, json.loads(r.body or b'{}')
    await A.TEN.update_one({'id': T}, {'$set': {'onboarding.character_at': A.now_ms()}})
    A.broadcast('activity', await A.activity(T, True), T)
    return 200, {'ok': True}


async def set_tool(A, T, email, role, o):
    """Step 3: the tool for the first task. Browser is always there; another one is ticked in the boss's Tools.
    An app not connected yet (Google Drive): nothing is saved, the answer is its Composio sign-in link {link}; Continue again once it is connected."""
    import staff_wiring as SW
    st = await state(A, T, email, role); g = st.get('guide') or {}
    if not g.get('steps') or not g['steps'][1]['done']: return 409, {'error': 'Connect a brain first.'}
    t = next((x for x in g['tools'] if x['id'] == o.get('tool')), None)
    if not t: return 400, {'error': 'Choose one of the tools shown.'}
    if not t.get('ready'):
        if t.get('needs') == 'composio': return 409, {'error': f'{t["name"]} comes through Composio: connect Composio first.', 'needs': 'composio'}
        import composio as CP
        try: return 200, {'link': await CP.link(A, T, t['id']), 'app': t['id']}
        except CP.ComposioError as e: return e.code, {'error': str(e)}
    boss = g['boss']
    if t['id'] != 'browser':
        code, w = await wiring(A, T, email, role, f'{SW.BASE}/{boss}', 'GET')
        br = (w.get('wiring') or w).get('brain') or {} if code < 400 else {}
        tools = list(br.get('tools') or [])
        body = {'tools': tools + ([t['id']] if t['kind'] == 'skill' and t['id'] not in tools else [])}
        if t['kind'] == 'app': body['apps'] = sorted(set((br.get('apps') if isinstance(br.get('apps'), list) else []) + [t['id']]))
        if t['kind'] == 'mcp':  # Composio apps (Sign in with Composio): the workspace MCP server, switched on for the boss
            code, d = await wiring(A, T, email, role, f'{SW.BASE}/{boss}/mcp', 'PUT', {'ids': sorted(set((br.get('mcp') or []) + [t['mcp']]))})
        else: code, d = await wiring(A, T, email, role, f'{SW.BASE}/{boss}/tools', 'PUT', body)
        if code >= 400: return code, {'error': d.get('error') or 'Could not give the tool to your agent.'}
    await A.TEN.update_one({'id': T}, {'$set': {'onboarding.tool': t['id']}, '$unset': {'onboarding.task_at': ''}})
    return 200, {'ok': True}


async def use_brain(A, T, email, role, o):
    """Step 2: Confirm. The brain they signed in is given to the boss (Agent Settings' route: its checks, its chats told)."""
    import staff_wiring as SW
    st = await state(A, T, email, role); g = st.get('guide') or {}
    b = next((x for x in g.get('brains') or [] if x['id'] == o.get('brain')), None)
    if not b: return 400, {'error': 'That brain is not ready yet: finish its sign-in in the Brain Pool first.'}
    code, d = await wiring(A, T, email, role, f'{SW.BASE}/{g["boss"]}/brain', 'PUT', {'id': b['id']})
    if code >= 400: return code, {'error': d.get('error') or 'Could not give the brain to your agent.'}
    return 200, {'ok': True, 'brain': b['name']}


async def task_sent(A, T, email, role, o):
    """Step 4: the guide sent the first task to the boss's Chat; done once it answers there."""
    await A.TEN.update_one({'id': T}, {'$set': {'onboarding.task_at': A.now_ms() - 1000}})
    return 200, {'ok': True}


async def connect_brain(A, T, email, role, o):
    """One key -> a Direct API brain, checked, then given to every agent here without a brain."""
    import staff_wiring as SW, direct_brain as DB
    prov, key = str(o.get('provider') or ''), str(o.get('key') or '').strip()
    if prov not in DB.PROVIDERS: return 400, {'error': 'Choose OpenAI or Anthropic.'}
    if not key: return 400, {'error': f'Paste your {DB.PROVIDERS[prov]["label"]} API key.'}
    model = str(o.get('model') or '') or DB.default_model(prov)
    code, d = await wiring(A, T, email, role, SW.POOL, 'POST', {'type': 'api', 'name': f'{DB.PROVIDERS[prov]["label"]} ({model})',
                                                                'provider': prov, 'model': model, 'token': key})
    if code >= 400: return code, d
    bid = d['id']
    code, v = await wiring(A, T, email, role, f'{SW.POOL}/{bid}/verify', 'POST', {})
    if code >= 400 or v.get('status') != 'working':
        await wiring(A, T, email, role, f'{SW.POOL}/{bid}', 'DELETE')  # a key that does not work is not kept
        return 400, {'error': f'The key did not work: {v.get("error") or code}'}
    given, kept = await give_all(A, T, email, role, bid)
    return 201, {'brain': bid, 'given_to': given, 'kept': kept}


async def give_all(A, T, email, role, bid):
    """Give this brain to every agent here that has none (Agent Settings' route: its checks, chats told). -> (given, kept)."""
    import staff_wiring as SW
    given, kept = [], []
    for s in [b['id'] for b in A.tbots(T)]:
        w = await SW.W(A).find_one({'tenant_id': T, 'staff': s}, {'brain': 1}) or {}
        if (w.get('brain') or {}).get('ref') or (w.get('brain') or {}).get('type'): kept.append(SW.agent_name(A, s)); continue
        c, _ = await wiring(A, T, email, role, f'{SW.BASE}/{s}/brain', 'PUT', {'id': bid})
        (given if c < 400 else kept).append(SW.agent_name(A, s))
    return given, kept


async def assign(A, T, email, role, o):
    """POST /api/onboarding/assign {brain}: a working brain from the Brain Pool for every agent without one."""
    st = await state(A, T, email, role)
    if not any(b['id'] == o.get('brain') for b in st.get('pool') or []): return 404, {'error': 'Choose a working brain from the Brain Pool.'}
    given, kept = await give_all(A, T, email, role, o['brain'])
    return 200, {'brain': o['brain'], 'given_to': given, 'kept': kept}


async def hello(A, T, email, role, o):
    """A first message to an agent from the app (Agent Settings' test route); the reply shows right away."""
    import staff_wiring as SW
    agents = [b['id'] for b in A.tbots(T)]
    staff = o.get('agent') if o.get('agent') in agents else (agents[0] if agents else None)
    if not staff: return 409, {'error': 'This workspace has no agents yet.'}
    text = str(o.get('text') or '').strip()[:500] or 'Hi! Introduce yourself in two sentences and tell me how you can help my business.'
    code, d = await wiring(A, T, email, role, f'{SW.BASE}/{staff}/test', 'POST', {'text': text})
    if code >= 400: return code, {'error': d.get('error') or 'The agent did not answer.'}
    await A.TEN.update_one({'id': T}, {'$set': {'onboarding.hello_at': A.now_ms()}})
    return 200, {'agent': SW.agent_name(A, staff), 'reply': d.get('reply') or ''}


async def api(A, req, p, method, email, T, role):
    if not p.startswith('/api/onboarding'): return None
    if role not in ('owner', 'admin'): return A.J(403, {'error': 'Workspace owner or admin only.'})
    o = (await A.jbody(req, 4000) or {}) if method == 'POST' else {}
    o = o if isinstance(o, dict) else {}
    if p == '/api/onboarding' and method == 'GET': return A.J(200, await state(A, T, email, role))
    if p == '/api/onboarding/brain' and method == 'POST': code, body = await connect_brain(A, T, email, role, o); return A.J(code, body)
    if p == '/api/onboarding/assign' and method == 'POST': code, body = await assign(A, T, email, role, o); return A.J(code, body)
    if p == '/api/onboarding/hello' and method == 'POST': code, body = await hello(A, T, email, role, o); return A.J(code, body)
    if p == '/api/onboarding/character' and method == 'POST': code, body = await set_character(A, T, email, role, o); return A.J(code, body)
    if p == '/api/onboarding/brain/use' and method == 'POST': code, body = await use_brain(A, T, email, role, o); return A.J(code, body)
    if p == '/api/onboarding/tool' and method == 'POST': code, body = await set_tool(A, T, email, role, o); return A.J(code, body)
    if p == '/api/onboarding/tool/reset' and method == 'POST':  # Choose another tool (step 4 goes back to step 3)
        await A.TEN.update_one({'id': T}, {'$unset': {'onboarding.tool': '', 'onboarding.task_at': ''}}); return A.J(200, {'ok': True})
    if p == '/api/onboarding/rerun' and method == 'POST':  # "Run again" when it is all done: back to step 1 (the brain step stays done while it works)
        await A.TEN.update_one({'id': T}, {'$unset': {f'onboarding.{k}': '' for k in ('character_at', 'tool', 'task_at', 'celebrated_at')},
                                           '$set': {'onboarding.rerun_at': A.now_ms()}}); return A.J(200, {'ok': True})
    if p == '/api/onboarding/hide' and method == 'POST':  # "Don't show this next time": the guide no longer opens on each visit
        await A.TEN.update_one({'id': T}, {'$set': {'onboarding.hidden': o.get('hidden') is not False}}); return A.J(200, {'ok': True})
    if p == '/api/onboarding/celebrated' and method == 'POST':  # the congratulations popup was seen
        await A.TEN.update_one({'id': T}, {'$set': {'onboarding.celebrated_at': A.now_ms()}}); return A.J(200, {'ok': True})
    if p == '/api/onboarding/task' and method == 'POST': code, body = await task_sent(A, T, email, role, o); return A.J(code, body)
    if p == '/api/onboarding/dismiss' and method == 'POST':
        await A.TEN.update_one({'id': T}, {'$set': {'onboarding.dismissed': True}}); return A.J(200, {'ok': True})
    return A.J(404, {'error': 'not found'})
