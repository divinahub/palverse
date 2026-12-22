"""Agents manage their own tools and MCP servers from a chat, and Alex (the Business Owner) adds agents to the team.
docs/agent-self-service.md. Set 2026-12-09.

Credentials never pass through a chat (whose messages Palverse logs and the agent's session keeps): the agent asks Palverse
for a one-time secure input link, the person types the key on that page, Palverse stores it encrypted where the tool needs
it, and the agent only learns "connected". Keys pasted into a chat anyway are cut out before anything stores or reads them.
A password the agent must type for a task (a website's sign-in, the computer's login) comes the same way (kind 'password'): the
agent gets only its id (sec_…), and Remote Chrome or the paired computer types it (secret_value) without the agent seeing it.
"""
import asyncio, datetime, hashlib, html, json, re, secrets, time, urllib.parse

TOOLS_SKILL, TEAM_SKILL = 'agent-tools', 'agent-team'
AUTO_IDS = {TOOLS_SKILL, TEAM_SKILL, 'automations', 'shell', 'desktop', 'colleagues', 'issues'}  # always on (added per turn), never ticked by hand
NO_SELF = set()                       # nothing is refused from a chat any more: Shell is always on for every agent (2026-12-09)
LINK_TTL_S = 30 * 60                  # a secure input link works for 30 minutes
DONE_KEEP_S = 24 * 3600               # its status (never the secret) is kept a day for the agent to check
MAX_TRIES = 5                         # wrong keys before the link closes
MAX_OPEN = 10                         # open links per workspace
SECRET_USE_S = 30 * 60                # a password entered for a task: typed by the agent's tools for 30 minutes, then deleted


def now_ms(): return int(time.time() * 1000)
def utc(s=0): return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=s)
def links(A): return A.db.secret_inputs
def expired(d): return d['expire_at'].replace(tzinfo=datetime.timezone.utc) < utc()


class ManageError(Exception):
    def __init__(self, code, msg): super().__init__(msg); self.code = code


KNOWN_ERRORS = ('ToolError', 'McpError', 'WiringError', 'DataError', 'ManageError')


# ---------------------------------------------------------------- keys pasted into a chat
SECRET_RE = re.compile(r'''(
    sk-(?:ant-|proj-|svcacct-)?[A-Za-z0-9_-]{20,}
  | (?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{20,}
  | xox[abposr]-[A-Za-z0-9-]{10,}
  | pat[A-Za-z0-9]{14}\.[a-f0-9]{64}
  | sb_(?:secret|publishable)_[A-Za-z0-9_-]{16,}
  | AIza[0-9A-Za-z_-]{35}
  | AKIA[0-9A-Z]{16}
  | \b\d{8,10}:[A-Za-z0-9_-]{35}\b
  | eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}
  | pv[bsk]_[A-Za-z0-9_-]{20,}
  | -----BEGIN[ A-Z]*PRIVATE[ ]KEY-----[\s\S]*?(?:-----END[ A-Z]*PRIVATE[ ]KEY-----|$)
  | (?:api[_ -]?key|access[_ -]?token|token|password|passwd|pwd|secret|mật[ ]khẩu)\s*[:=]\s*\S{6,}
)''', re.X | re.I)


def redact(text):
    """-> (text with every key-like value replaced, how many were found)."""
    return SECRET_RE.subn('[secret removed]', text or '')


async def scrub(A, wire, ch, msg):
    """A chat message that carries a key: cut it out before the chat log, the agent or Palverse's history see it, delete the
    message in Telegram where the bot may, and tell the chat how to send keys instead."""
    clean, n = redact(msg.text)
    if not n: return msg
    msg.text = clean
    import staff_wiring as SW
    deleted = False
    if wire['channel'].get('type') == 'telegram_bot' and msg.message_id:
        try: await asyncio.to_thread(SW.tg_call, ch.token(A, wire), 'deleteMessage', {'chat_id': msg.chat_id, 'message_id': msg.message_id}); deleted = True
        except Exception: pass
    note = ('🔒 That message looked like it held a password or API key, so I ' + ('deleted it from this chat and ' if deleted else '')
            + 'did not keep or read the key.' + ('' if deleted else ' Please delete that message yourself.')
            + ' Never paste keys or passwords here: ask me for a secure link and type it there (for a tool, or a password I need to sign in).')
    try: await ch.send(A, wire, msg.chat_id, note)
    except Exception as e: print('agent_manage: scrub note failed', type(e).__name__, flush=True)
    return msg


# ---------------------------------------------------------------- secure input links
TOOL_FORMS = {  # what the page asks for each tool (the same fields as the ☰ menu → Connectors)
    'airtable': ('Airtable', [('key', 'Airtable personal access token', 'password', True)]),
    'supabase': ('Supabase', [('url', 'Project URL (https://….supabase.co)', 'text', True), ('key', 'API key (sb_secret_… or sb_publishable_…)', 'password', True)]),
    'buffer': ('Buffer', [('key', 'Buffer API key (Buffer → Settings → API)', 'password', True)]),
    'speech': ('Speech', [('key', 'ElevenLabs API key (optional)', 'password', False), ('everai', 'EverAI API key (optional)', 'password', False)]),
}


def form_of(A, d):
    """-> (title, [(name, label, type, required, options)]) for a link record."""
    k = d['kind']
    if k == 'mcp': return f'MCP server “{d.get("label") or ""}”', [('token', 'Token or API key', 'password', True, None), ('header', 'Header (leave empty for Authorization)', 'text', False, None)]
    if k == 'tool': t, f = TOOL_FORMS[d['target']]; return t, [x + (None,) for x in f]
    if k == 'llm':
        import tool_accounts as TA
        return 'AI key for Images and Video Maker', [('provider', 'Provider', 'select', True, [(p, v['label']) for p, v in TA.LLM_PROV.items()]),
                                              ('name', 'A name for this key', 'text', True, None), ('key', 'API key', 'password', True, None)]
    if k == 'email':
        import tool_accounts as TA
        return f'Mailbox for {d.get("label") or "the agent"}', [('provider', 'Mail provider', 'select', True, [(p, v['label']) for p, v in TA.MAIL_PROVIDERS.items() if p != 'custom']),
                                                                ('address', 'Email address', 'email', True, None), ('password', 'Password or app password', 'password', True, None)]
    if k == 'telegram': return f'Telegram bot for {d.get("label") or "the agent"}', [('token', 'Bot token from @BotFather', 'password', True, None)]
    if k == 'password': return f'Password for {d.get("label") or "a sign-in"}', [('value', 'Password or code', 'password', True, None)]
    raise ManageError(400, 'unknown link')


async def request_wire(A, d):
    import staff_wiring as SW
    c = d.get('chat') or {}
    if c.get('wid') and c.get('chat_id'):
        return await SW.W(A).find_one({'id': c['wid'], 'tenant_id': d['tenant_id'], 'staff': d['staff']})
    return None


async def requesting_bot(A, d):
    if 'telegram_bot' in d:
        username = d['telegram_bot']
    else:
        wire = await request_wire(A, d)
        ch = (wire or {}).get('channel') or {}
        username = ch.get('bot_username') if ch.get('type') == 'telegram_bot' else None
    return username if isinstance(username, str) and re.fullmatch(r'[A-Za-z0-9_]{1,32}', username) else None


async def new_link(A, tok, kind, target, label=''):
    """A one-time page for a credential (the caller checked the person may ask). -> {id, url, expires_in_min, note}."""
    chat = tok.get('chat') or {}
    T = tok['tenant_id']
    if await links(A).count_documents({'tenant_id': T, 'status': 'pending', 'expire_at': {'$gt': utc()}}) >= MAX_OPEN:
        raise ManageError(429, f'{MAX_OPEN} secure links are already open in this workspace; use them or let them expire first')
    secret = 'pvk_' + secrets.token_urlsafe(24)
    d = {'id': 'sec_' + secrets.token_hex(6), 'hash': hashlib.sha256(secret.encode()).hexdigest(), 'tenant_id': T, 'staff': tok['staff'],
         'kind': kind, 'target': target, 'label': label, 'status': 'pending', 'tries': 0,
         'chat': {k: chat.get(k) for k in ('wid', 'chat_id', 'by', 'role', 'email')}, 'created': now_ms(), 'expire_at': utc(LINK_TTL_S)}
    form_of(A, d)  # a kind the page can show
    d['telegram_bot'] = await requesting_bot(A, d)
    await links(A).insert_one(dict(d))
    return {'id': d['id'], 'url': f'{A.BASE}/api/secret/{secret}', 'expires_in_min': LINK_TTL_S // 60,
            'note': 'Send the person this link. It opens a private form; the key goes straight to Palverse, never into this chat. One use, 30 minutes.'}


def link_view(d):
    return {'id': d['id'], 'kind': d['kind'], 'target': d['target'], 'label': d.get('label'),
            'status': 'expired' if d['status'] == 'pending' and expired(d) else d['status'], 'result': d.get('result')}


PAGE_CSS = ('body{font:16px system-ui;margin:0;padding:32px 16px;background:#0b1220;color:#eef}main{max-width:460px;margin:auto}'
            'h1{font-size:20px}label{display:block;margin:14px 0 4px;color:#9ab;font-size:14px}input,select{width:100%;box-sizing:border-box;'
            'padding:11px;border-radius:9px;border:1px solid #ffffff30;background:#121a2c;color:#eef;font:15px system-ui}'
            'button{margin-top:18px;width:100%;padding:12px;border:0;border-radius:9px;background:#3b6fe0;color:#fff;font:600 15px system-ui}'
            '.err{background:#4a1f2a;border:1px solid #a33;padding:10px;border-radius:8px}.ok{color:#7fd69a}a{color:#7fb3ff}'
            'a.back{display:inline-block;padding:12px 16px;border-radius:9px;background:#3b6fe0;color:#fff;font-weight:600;text-decoration:none}'
            'small{color:#9ab;display:block;margin-top:16px;line-height:1.5}')


def page(A, title, body, code=200):
    h = {'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store, max-age=0', 'referrer-policy': 'no-referrer',
         'x-robots-tag': 'noindex', 'content-security-policy': "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"}
    doc = (f'<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><meta name=robots content=noindex>'
           f'<title>{html.escape(title)}</title><style>{PAGE_CSS}</style><main><h1>{html.escape(title)}</h1>{body}</main>')
    return A.send(code, doc.encode(), h)


def form_html(A, d, err=''):
    title, fields = form_of(A, d)
    e = html.escape
    rows = ''.join(f'<label for="{e(n)}">{e(lbl)}</label>' + (f'<select id="{e(n)}" name="{e(n)}">' + ''.join(f'<option value="{e(v)}">{e(t)}</option>' for v, t in opts) + '</select>'
                   if typ == 'select' else f'<input id="{e(n)}" name="{e(n)}" type="{e(typ)}" autocomplete="off" spellcheck="false"{" required" if req else ""}>')
                   for n, lbl, typ, req, opts in fields)
    return ((f'<p class="err">{e(err)}</p>' if err else '') + f'<p>Your Palverse agent asked for this for {e(d["chat"].get("by") or "you")}.</p>'
            f'<form method=post>{rows}<button>Save securely</button></form>'
            + ('<small>Palverse keeps it encrypted for 30 minutes and types it for your agent where it signs in. It is not shown in the chat, '
               'not given to the agent and not kept in any history; after 30 minutes it is deleted. This link works once.</small>' if d['kind'] == 'password' else
               '<small>The key goes only to Palverse, is stored encrypted and is used by your workspace\'s tools. It is not shown in the chat, '
               'not given to the agent and not kept in any history. This link works once.</small>'))


async def saved_page(A, d, note):
    bot = await requesting_bot(A, d)
    back = (f'<a class="back" href="https://t.me/{bot}">Back to Telegram</a>' if bot
            else '<p>You can close this page and go back to the chat.</p>')
    return page(A, 'Saved', f'<p class="ok">{html.escape(note["text"])}.</p>{note.get("html") or ""}{back}')


async def secret_page(A, req, p, method):
    """GET/POST /api/secret/<pvk_…> (no Palverse login: the one-time link is the permission)."""
    m = re.fullmatch(r'/api/secret/(pvk_[A-Za-z0-9_-]{20,64})', p)
    d = await links(A).find_one({'hash': hashlib.sha256(m[1].encode()).hexdigest()}) if m else None
    if d and d['status'] == 'done' and method == 'GET' and not expired(d) and d.get('result'):
        return await saved_page(A, d, {'text': d['result']})
    if not d or d['status'] != 'pending' or expired(d):
        return page(A, 'This link is closed', '<p>It was used, it expired, or it is wrong. Ask your agent for a new one.</p>', 404)
    title = form_of(A, d)[0]
    if method == 'GET': return page(A, title, form_html(A, d))
    if method != 'POST': return page(A, 'Not allowed', '', 405)
    raw = b''
    async for chunk in req.stream():
        raw += chunk
        if len(raw) > 20000: return page(A, title, form_html(A, d, 'That was too long.'), 413)
    body = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode('utf-8', 'replace')).items()}
    raw = b''
    # claim the link so two submissions cannot both apply; a failed try gives it back
    if not await links(A).find_one_and_update({'id': d['id'], 'status': 'pending'}, {'$set': {'status': 'saving'}}):
        return page(A, 'This link is closed', '<p>It was just used. Ask your agent for a new one if needed.</p>', 409)
    try:
        note = await apply_link(A, d, body)
    except Exception as e:
        known = type(e).__name__ in KNOWN_ERRORS
        msg = str(e) if known else 'Palverse could not save it. Try again.'
        if not known: print('agent_manage: apply failed', d['kind'], type(e).__name__, flush=True)  # never the exception text: it may quote the key
        tries = d['tries'] + 1
        if tries >= MAX_TRIES:
            await links(A).update_one({'id': d['id']}, {'$set': {'status': 'failed', 'result': msg, 'tries': tries, 'expire_at': utc(DONE_KEEP_S)}})
            return page(A, 'Link closed', f'<p class="err">{html.escape(msg)}</p><p>Too many tries: ask your agent for a new link.</p>', 400)
        await links(A).update_one({'id': d['id']}, {'$set': {'status': 'pending', 'tries': tries}})
        return page(A, title, form_html(A, d, msg), 400)
    finally:
        body.clear()  # the plain key is not kept in this process beyond the request
    keep = SECRET_USE_S if d['kind'] == 'password' else DONE_KEEP_S  # the expiry deletes the record, and with it a password's ciphertext
    await links(A).update_one({'id': d['id']}, {'$set': {'status': 'done', 'result': note['text'], 'done': now_ms(), 'expire_at': utc(keep)}})
    await tell_chat(A, d, '✅ ' + note['text'] + ' (entered on the secure page; the key is not in this chat).')
    return await saved_page(A, d, note)


async def tell_chat(A, d, text):
    import staff_wiring as SW
    c = d.get('chat') or {}
    wire = await request_wire(A, d)
    ch = SW.CHANNELS.get(((wire or {}).get('channel') or {}).get('type'))
    if not ch: return
    try: await ch.send(A, wire, str(c['chat_id']), text)
    except Exception as e: print('agent_manage: chat note failed', type(e).__name__, flush=True)


async def apply_link(A, d, body):
    """Store the credential where its tool reads it. -> {'text': what happened (no secret), 'html'?: more for the page}."""
    T, staff, k = d['tenant_id'], d['staff'], d['kind']
    who = (d.get('chat') or {}).get('email') or f'agent:{staff}'
    form_of(A, d)
    if k == 'mcp':
        import mcp_pool as MP
        s = await MP.coll(A).find_one({'tenant_id': T, 'id': d['target']})
        if not s: raise ManageError(404, 'That MCP server was removed from the workspace.')
        hdr = (body.get('header') or '').strip() or s.get('header') or 'Authorization'
        await MP.coll(A).update_one({'id': s['id']}, {'$set': {**MP.secret_fields(A, {'token': body.get('token') or None, 'header': hdr}), 'auth': 'token', 'updated': now_ms()}})
        s = await MP.check(A, await MP.coll(A).find_one({'id': s['id']}))
        if s['status'] != 'ready': raise ManageError(400, f'{s["name"]}: {s.get("error") or "the server did not accept it"}')
        return {'text': f'MCP server {s["name"]} connected: {len(s.get("tools") or [])} tools'}
    if k in ('tool', 'email'):
        import tool_accounts as TA
        return {'text': (await TA.connect(A, T, staff, d['target'] if k == 'tool' else 'email', {**body, **({'name': ''} if k == 'email' else {})}, who)).rstrip('.')}
    if k == 'llm':
        import tool_accounts as TA
        r = await TA.llm_api(A, None, '', 'POST', body, T, who)
        j = json.loads(r.body)
        if r.status_code >= 400: raise ManageError(r.status_code, j.get('error') or 'The key was not saved.')
        return {'text': f'AI key “{j["key"]["name"]}” added to the workspace\'s AI keys'}
    if k == 'telegram':
        j = await wiring(A, T, d['target'], '/channel', 'PUT', {'type': 'telegram_bot', 'token': (body.get('token') or '').strip()}, who)
        user, code = (j.get('channel') or {}).get('bot_username') or '', j.get('pair_code')
        link = f'https://t.me/{user}?start={code}' if user and code else ''
        return {'text': f'Telegram bot @{user} connected to {d.get("label") or d["target"]}',
                'html': (f'<p>Open <a href="{html.escape(link)}">@{html.escape(user)}</a> in Telegram and press Start to link your chat (within 30 minutes).</p>' if link else '')}
    if k == 'password':
        value = body.get('value') or ''
        if not value or len(value) > 500: raise ManageError(400, 'Type the password (up to 500 characters).')
        sealed = A.enc_key(value)
        if not sealed: raise ManageError(503, 'Palverse cannot store it securely right now.')
        await links(A).update_one({'id': d['id']}, {'$set': {'value_enc': sealed}})
        return {'text': f'Password for {d.get("label") or "the sign-in"} received: your agent can use it for 30 minutes'}
    raise ManageError(400, 'unknown link')


async def secret_value(A, T, staff, sid):
    """-> (the password a person entered for this agent (kind 'password', id sec_…), its label), or ManageError. For the tools
    that type it (Remote Chrome, the paired computer): never returned to the agent, a chat or a log."""
    if not isinstance(sid, str) or not re.fullmatch(r'sec_[0-9a-f]{12}', sid): raise ManageError(400, 'secret: send the id of a password link (sec_…)')
    d = await links(A).find_one({'id': sid, 'tenant_id': T, 'staff': staff, 'kind': 'password'})
    if not d or expired(d): raise ManageError(404, f'{sid} is not a password for you, or it expired (30 minutes): ask for a new link')
    if d['status'] != 'done' or not d.get('value_enc'): raise ManageError(409, f'{sid}: the person has not entered the password yet')
    value = A.dec_key(d['value_enc'])
    if not value: raise ManageError(503, 'Palverse cannot read that password: ask for a new link')
    return value, d.get('label') or 'a sign-in'


# ---------------------------------------------------------------- calling Agent Settings for an agent
class _Req:
    def __init__(self, body): self._b = json.dumps(body).encode() if body is not None else b''; self.headers = {}
    async def stream(self): yield self._b


async def wiring(A, T, staff, sub, method, body, who):
    """The same rules as Agent Settings (workspace permissions, validation), for a change an owner/admin asked for in a chat."""
    import staff_wiring as SW
    r = await SW.settings(A, _Req(body), SW.BASE + '/' + staff + sub, method, who, T, 'admin', agent=True)
    j = json.loads(r.body or b'{}')
    if r.status_code >= 400: raise ManageError(r.status_code, j.get('error') or 'Palverse refused the change.')
    return j


async def connect_app(A, T, staff, br, toolkit, who):
    """A Composio app the person wants this agent to use: a hosted sign-in link (the workspace's Composio API key), and the app
    added to this agent's Composio apps so it can use it from the next message once the sign-in is done."""
    import composio as CP
    if not await CP.row(A, T):
        signed = CP.connect_pub(await CP.connect_server(A, T))
        raise ManageError(409, 'Composio apps are connected through Composio\'s own sign-in here: ask the person to connect the app at https://app.composio.dev'
                          if signed and signed['signed_in'] else
                          'Composio is not connected: the workspace owner adds a Composio API key in the ☰ menu → Connectors → Composio first.')
    try: url = await CP.link(A, T, toolkit)
    except CP.ComposioError as e: raise ManageError(e.code, str(e)) from None
    apps = br.get('apps') if isinstance(br.get('apps'), list) else None  # None: every app of the workspace already
    ticked = apps is None and 'composio' in (br.get('tools') or [])
    if not ticked:
        try:
            await wiring(A, T, staff, '/tools', 'PUT', {'tools': [t for t in br.get('tools') or [] if t not in AUTO_IDS], 'apps': sorted(set(apps or []) | {toolkit})}, who)
            ticked = True
        except ManageError as e: print('connect app: tick', T, staff, toolkit, e, flush=True)
    return {'sign_in_url': url, 'app': toolkit, 'ticked': ticked,
            'note': 'Send the person this sign-in link (no key in it). Once they finish it, the app works for you from the next message.'
                    + ('' if ticked else ' It is not ticked in your Tools yet: the owner ticks it in Agent Settings → Tools.')}


def admin_only(tok, what):
    """-> who asked (their Palverse email when known). Only an owner or admin who linked the chat may change things."""
    chat = tok.get('chat') or {}
    if chat.get('role') not in ('owner', 'admin'):
        raise ManageError(403, f'only the workspace owner or an admin can {what}; tell the person to ask them')
    return chat.get('email') or f'agent:{tok["staff"]}'


# ---------------------------------------------------------------- /api/agent/manage (every agent: its own tools and MCP servers)
async def overview(A, T, staff):
    import staff_wiring as SW, mcp_pool as MP
    w = await SW.W(A).find_one({'tenant_id': T, 'staff': staff}) or {}
    br = w.get('brain') or {}
    cat = await SW.skills_catalog(A, tenant=T) or {}
    tp = await SW.tperm(A, T)
    acct = await SW.skill_accounts(A, T, tp) or {}
    mine = [t for t in br.get('tools') or [] if t not in AUTO_IDS]
    skills = [{'id': s['id'], 'label': s['label'], 'summary': s['summary'], 'risk': s['risk'], 'on': s['id'] in mine,
               **({'workspace': True} if s.get('workspace') else {}),
               **({'needs': acct[s['id']]['how']} if s['id'] in acct and not acct[s['id']]['ok'] else {}),
               **({} if s.get('available', True) else {'unavailable': True})}
              for s in cat.get('skills', []) if s['id'] not in AUTO_IDS]
    used = await MP.used_by(A, T)
    servers = [{**{k: v for k, v in MP.pub(s, used.get(s['id'], [])).items() if k in ('id', 'name', 'url', 'auth', 'status', 'error', 'agents')},
                'tools': len(s.get('tools') or []), 'mine': s['id'] in (br.get('mcp') or [])} async for s in MP.coll(A).find({'tenant_id': T}).sort('created', 1)]
    return {'staff': staff, 'tools': mine, 'mcp': br.get('mcp') or [], 'skills': skills, 'mcp_servers': servers, 'brain': bool(br),
            'may': {'tools': bool(SW.CUSTOMER_TOOLS and SW.can(tp, 'brains', 'tools')), 'mcp': bool(SW.can(tp, 'brains', 'mcp')),
                    'install_skills': skills_ok(tp)},
            'connect': sorted(TOOL_FORMS) + ['email', 'llm'], 'connect_app': 'connect-app SLUG: a Composio app (gmail, googledrive, slack, notion…) -> its sign-in link'}


# ---------------------------------------------------------------- workspace skills (docs/agent-skills.md → Workspace skills)
# System skills are ours (the repo's skills/, deployed). Workspace skills are written by a workspace's agents when its owner or an
# admin asks: a folder of the agent's own workspace, installed on the agent host for the whole workspace, ws-<name> for every agent.
SKILL_PATH_RE = re.compile(r'^[A-Za-z0-9._ -]+(/[A-Za-z0-9._ -]+){0,5}/?$')


def skills_ok(tp):
    import staff_wiring as SW
    return bool(SW.CUSTOMER_TOOLS and SW.can(tp, 'brains', 'tools'))


def skill_log(A): return A.db.tenant_skills  # who installed each workspace skill, when, from which agent (the files are on the agent host)


async def skills_list(A, T, staff, br):
    import staff_wiring as SW
    own = await SW.tenant_skills(A, T, fresh=True)
    log = {d['name']: d async for d in skill_log(A).find({'tenant_id': T})}
    users = {}
    async for w in SW.W(A).find({'tenant_id': T, 'brain.tools': {'$regex': '^ws-'}}, {'staff': 1, 'brain.tools': 1}):
        for t in (w.get('brain') or {}).get('tools') or []: users.setdefault(t, []).append(w['staff'])
    mine = set(br.get('tools') or [])
    return {'skills': [{k: x.get(k) for k in ('id', 'name', 'label', 'summary', 'description', 'risk', 'version')}
                       | {'on': x['id'] in mine, 'agents': sorted(users.get(x['id'], [])),
                          **({k: log[x['name']].get(k) for k in ('by', 'staff', 'at', 'source') if log[x['name']].get(k)} if x.get('name') in log else {})}
                       for x in own.get('skills', [])],
            'invalid': own.get('invalid', {}),
            'packs': [{k: x.get(k) for k in ('id', 'source', 'skills', 'setup', 'setup_candidates')} for x in own.get('packs', [])]}


GITHUB_RE = re.compile(r'^(https://(www\.)?github\.com/|github:)[^\s]{3,490}$')


async def host_skills(A, T, sub, body, timeout=60):
    import remote_agents as RAG
    if sub == '/github':  # the largest repository the agent host may download (Administration → System Settings)
        import system_settings as SS
        body = body | {'repo_max_mb': await SS.github_repo_mb(A)}
    code, d = await RAG.remote(A, 'POST', f'/tenant/{urllib.parse.quote(T, safe="")}/skills{sub}', body, timeout)
    if code in (404, 405) and str(d.get('error') or d.get('detail') or '') in ('Not Found', 'Method Not Allowed', ''):
        raise ManageError(503, 'The agent host does not offer workspace skills yet (it needs an update).')
    if code != 200:
        e = ManageError(code if 400 <= code < 500 else 502, str(d.get('error') or 'The agent host refused it.'))
        e.extra = {k: d[k] for k in ('choices', 'sha') if k in d}
        raise e
    return d


async def skill_review(A, T, o):
    """A GitHub link -> what the skill is and does (files, commands, packages, warnings, the commit), installing nothing."""
    url = str(o.get('github') or '').strip()
    if not GITHUB_RE.match(url): raise ManageError(400, 'send a GitHub link to the skill (https://github.com/owner/repo/tree/main/path)')
    d = await host_skills(A, T, '/github', {'tenant': T, 'url': url, 'review': True, **({'name': str(o['name'])} if o.get('name') else {})}, 180)
    if d.get('pack'):  # a repo or folder of several skills: install them together as a pack (they share files such as a kit/)
        return d | {'next': ('Show the person this review: the pack, its skills, what they share, the setup candidates and every warning. '
                             f'To install the whole pack: skill-install {url} --sha {d["source"]["sha"]} --pack. '
                             'Or install one skill alone with its link from choices (only if it does not use the shared files).')}
    installed = await skill_log(A).find_one({'tenant_id': T, 'name': d.get('install_name')})
    return d | {'installed': ({k: installed.get(k) for k in ('by', 'at', 'source')} if installed else None),
                'next': f'Show the person this review. To install exactly this version: skill-install {url} --sha {d["source"]["sha"]}'}


async def skill_install(A, T, staff, br, o, who):
    import staff_wiring as SW
    if not skills_ok(await SW.tperm(A, T)): raise ManageError(403, 'Tools are not enabled for this workspace. Ask Palverse to turn them on.')
    named = {'name': str(o['name'])} if o.get('name') else {}
    if o.get('github'):  # from GitHub: exactly the commit the review showed
        url, sha = str(o['github']).strip(), str(o.get('sha') or '')
        if not GITHUB_RE.match(url): raise ManageError(400, 'send a GitHub link to the skill (https://github.com/owner/repo/tree/main/path)')
        if not re.fullmatch(r'[0-9a-f]{40}', sha): raise ManageError(400, 'review it first (skill-review LINK) and install with the --sha it shows')
        if o.get('pack'): return await pack_install(A, T, staff, br, url, sha, named, o, who)
        d = await host_skills(A, T, '/github', {'tenant': T, 'url': url, 'sha': sha, **named}, 120)
        where = {'source': d.get('source'), 'path': None}
    else:
        path = str(o.get('path') or '').strip()
        if not SKILL_PATH_RE.match(path) or '..' in path.split('/'): raise ManageError(400, 'give the skill folder as a path in your workspace, e.g. skills/my-skill')
        d = await host_skills(A, T, '', {'tenant': T, 'staff': staff, 'path': path, **named})
        where = {'path': path, 'source': None}
    SW.forget_tenant_skills(T)
    await skill_log(A).update_one({'tenant_id': T, 'name': d['name']}, {'$set': {'by': who, 'staff': staff, **where, 'at': now_ms(),
                                                                                  'version': d.get('version')}}, upsert=True)
    out = {'skill': {k: d.get(k) for k in ('id', 'name', 'label', 'summary', 'version')}, 'updated': bool(d.get('updated')),
           **({'source': d['source']} if d.get('source') else {}), **({'needs_packages': d['packages']} if d.get('packages') else {})}
    if o.get('attach', True) and d['id'] not in (br.get('tools') or []):
        cur = [t for t in br.get('tools') or [] if t not in AUTO_IDS]
        j = await wiring(A, T, staff, '/tools', 'PUT', {'tools': sorted(set(cur) | {d['id']})}, who)
        out['tools'] = [t for t in (j.get('brain') or {}).get('tools') or [] if t not in AUTO_IDS]
    out['note'] = ('Updated: agents that use it are told to read it again on their next message.' if out['updated'] else
                   'Installed for the whole workspace. It works from the next message; other agents can switch it on with tools --add ' + d['id'] + '.')
    return out


def pack_log(A): return A.db.tenant_skill_packs  # who installed each pack, from where, its setup runs


async def pack_install(A, T, staff, br, url, sha, named, o, who):
    import staff_wiring as SW
    d = await host_skills(A, T, '/github', {'tenant': T, 'url': url, 'sha': sha, 'pack': True, **named}, 180)
    SW.forget_tenant_skills(T)
    await pack_log(A).update_one({'tenant_id': T, 'pack': d['pack']}, {'$set': {'by': who, 'staff': staff, 'source': d.get('source'), 'at': now_ms(),
                                                                                'skills': d.get('skills')}}, upsert=True)
    for n in d.get('replaced') or []: await skill_log(A).delete_one({'tenant_id': T, 'name': n})
    out = {k: d.get(k) for k in ('pack', 'skills', 'replaced', 'setup_candidates', 'source')}
    if o.get('attach', True):
        cur = [t for t in br.get('tools') or [] if t not in AUTO_IDS]
        j = await wiring(A, T, staff, '/tools', 'PUT', {'tools': sorted(set(cur) | set(d.get('skills') or []))}, who)
        out['tools'] = [t for t in (j.get('brain') or {}).get('tools') or [] if t not in AUTO_IDS]
    out['note'] = ('Installed the pack for the whole workspace. ' + (
        'It needs its one-time setup before its skills work: read the setup candidate (e.g. ' + d['setup_candidates'][0] + ') in the pack, tell the '
        'person what it installs and downloads, and on a "yes" run skill-setup ' + d['pack'] + ' <script>.' if d.get('setup_candidates') else
        'It has no setup script; its skills work from the next message.'))
    return out


async def pack_setup(A, T, pack, o, who):
    import staff_wiring as SW, remote_agents as RAG
    if not skills_ok(await SW.tperm(A, T)): raise ManageError(403, 'Tools are not enabled for this workspace. Ask Palverse to turn them on.')
    script, args = str(o.get('script') or ''), o.get('args') or []
    code, d = await RAG.remote(A, 'POST', f'/tenant/{urllib.parse.quote(T, safe="")}/packs/{pack}/setup', {'tenant': T, 'script': script, 'args': args, 'by': who}, 30)
    if code != 200: raise ManageError(code if 400 <= code < 500 else 502, str(d.get('error') or 'The setup did not start.'))
    await pack_log(A).update_one({'tenant_id': T, 'pack': pack}, {'$push': {'setups': {'by': who, 'script': script, 'args': args, 'at': now_ms()}}}, upsert=True)
    SW.forget_tenant_skills(T)
    return d | {'note': d.get('note', '') + ' Check it with skill-setup-status ' + pack + '; tell the person when it is done (or what failed).'}


async def pack_status(A, T, pack):
    import remote_agents as RAG
    code, d = await RAG.remote(A, 'GET', f'/tenant/{urllib.parse.quote(T, safe="")}/packs/{pack}/setup', None, 30)
    if code != 200: raise ManageError(code if 400 <= code < 500 else 502, str(d.get('error') or 'The agent host did not answer.'))
    return d


async def pack_remove(A, T, pack, who):
    import staff_wiring as SW, remote_agents as RAG
    code, d = await RAG.remote(A, 'DELETE', f'/tenant/{urllib.parse.quote(T, safe="")}/packs/{pack}', None, 60)
    if code != 200: raise ManageError(code if 400 <= code < 500 else 502, str(d.get('error') or 'The pack was not removed.'))
    SW.forget_tenant_skills(T)
    ids = d.get('skills') or []
    users = sorted({w['staff'] async for w in SW.W(A).find({'tenant_id': T, 'brain.tools': {'$in': ids}}, {'staff': 1})}) if ids else []
    if ids: await SW.W(A).update_many({'tenant_id': T}, {'$pull': {'brain.tools': {'$in': ids}}})
    await pack_log(A).delete_one({'tenant_id': T, 'pack': pack})
    return {'removed': pack, 'skills': ids, 'agents': users, 'note': 'Removed the pack, its skills and everything its setup downloaded.'}


async def skill_remove(A, T, name, who):
    import staff_wiring as SW, remote_agents as RAG
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,36}', name): raise ManageError(400, 'unknown skill')
    code, d = await RAG.remote(A, 'DELETE', f'/tenant/{urllib.parse.quote(T, safe="")}/skills/{name}', None, 30)
    if code == 404 and d.get('error') == 'Not Found': raise ManageError(503, 'The agent host does not offer workspace skills yet (it needs an update).')
    if code != 200: raise ManageError(code if 400 <= code < 500 else 502, str(d.get('error') or 'The skill was not removed.'))
    SW.forget_tenant_skills(T)
    sid = 'ws-' + name
    users = [w['staff'] async for w in SW.W(A).find({'tenant_id': T, 'brain.tools': sid}, {'staff': 1})]
    await SW.W(A).update_many({'tenant_id': T, 'brain.tools': sid}, {'$pull': {'brain.tools': sid}})
    await skill_log(A).delete_one({'tenant_id': T, 'name': name})
    return {'removed': sid, 'agents': users, 'note': 'Removed from the workspace and from every agent that had it.'}


async def attach(A, T, staff, br, sid, on, who):
    ids = sorted((set(br.get('mcp') or []) | {sid}) if on else (set(br.get('mcp') or []) - {sid}))
    j = await wiring(A, T, staff, '/mcp', 'PUT', {'ids': ids}, who)
    return (j.get('brain') or {}).get('mcp') or ids


async def manage_api(A, req, p, method, tok):
    """/api/agent/manage[/tools | /connect/<tool> | /mcp[/<id>[/attach|/detach|/token|/signin|/test]] | /links/<id>]"""
    T, staff = tok['tenant_id'], tok['staff']
    J = A.J
    try:
        sub = p[len('/api/agent/manage'):]
        if sub == '' and method == 'GET': return J(200, await overview(A, T, staff))
        if (m := re.fullmatch(r'/links/(sec_[0-9a-f]{12})', sub)) and method == 'GET':
            d = await links(A).find_one({'id': m[1], 'tenant_id': T})
            return J(200, link_view(d)) if d else J(404, {'error': 'no such link (they are kept a day)'})
        if sub == '/files' or sub.startswith('/files/'):  # its public files (public_files.py): publish, list, remove
            import public_files as PF
            return await PF.agent_api(A, req, sub, method, tok)
        o = await A.jbody(req, 20000) if method in ('POST', 'PUT') else {}
        o = o if isinstance(o, dict) else {}
        import staff_wiring as SW, mcp_pool as MP
        br = (await SW.W(A).find_one({'tenant_id': T, 'staff': staff}) or {}).get('brain') or {}
        if sub == '/skills' and method == 'GET': return J(200, await skills_list(A, T, staff, br))
        if sub == '/skills/review' and method == 'POST': return J(200, await skill_review(A, T, o))  # anyone may ask what a link holds
        if sub == '/skills' and method == 'POST':
            return J(201, await skill_install(A, T, staff, br, o, admin_only(tok, 'install skills')))
        if m := re.fullmatch(r'/skills/packs/([a-z0-9][a-z0-9-]{1,36})(/setup)?', sub):
            if m[2] and method == 'POST': return J(200, await pack_setup(A, T, m[1], o, admin_only(tok, 'set up skill packs')))
            if m[2] and method == 'GET': return J(200, await pack_status(A, T, m[1]))
            if not m[2] and method == 'DELETE': return J(200, await pack_remove(A, T, m[1], admin_only(tok, 'remove skill packs')))
        if (m := re.fullmatch(r'/skills/([a-z0-9-]{2,40})', sub)) and method == 'DELETE':
            return J(200, await skill_remove(A, T, m[1].removeprefix('ws-'), admin_only(tok, 'remove skills')))
        if sub == '/tools' and method == 'PUT':
            who = admin_only(tok, "change an agent's tools")
            add, rem = [str(x) for x in o.get('add') or []], [str(x) for x in o.get('remove') or []]
            if bad := (set(add) & NO_SELF): raise ManageError(403, f'{", ".join(sorted(bad))} can only be given in Palverse → Agent Settings, not from a chat')
            if set(add + rem) & AUTO_IDS: raise ManageError(400, 'agent-tools, agent-team, automations and shell are always on')
            cur = [t for t in br.get('tools') or [] if t not in AUTO_IDS]
            j = await wiring(A, T, staff, '/tools', 'PUT', {'tools': sorted((set(cur) | set(add)) - set(rem))}, who)
            return J(200, {'tools': [t for t in (j.get('brain') or {}).get('tools') or [] if t not in AUTO_IDS],
                           'note': 'Saved. The new tools work from the next message (a fresh session that still sees the recent chat).'})
        if (m := re.fullmatch(r'/connect/app/([a-z0-9][a-z0-9_-]{0,63})', sub)) and method == 'POST':  # a Composio app: its sign-in link, and the app ticked for this agent
            return J(200, await connect_app(A, T, staff, br, m[1], admin_only(tok, 'connect apps')))
        if (m := re.fullmatch(r'/connect/([a-z-]{2,20})', sub)) and method == 'POST':
            who = admin_only(tok, 'connect accounts')
            t = m[1]
            if t in TOOL_FORMS: return J(201, await new_link(A, tok, 'tool', t, TOOL_FORMS[t][0]))
            if t == 'email': return J(201, await new_link(A, tok, 'email', staff, SW.staff_name(A, staff)))
            if t == 'llm': return J(201, await new_link(A, tok, 'llm', '', 'AI key'))
            raise ManageError(400, f'{t} has nothing to connect from a chat (see the ☰ menu → Connectors)')
        if sub == '/secret' and method == 'POST':  # a password or code the agent must type for this task (anyone in the chat)
            label = re.sub(r'[\x00-\x1f<>]', '', str(o.get('label') or '')).strip()[:80]
            if not label: raise ManageError(400, 'label: say what the password is for, e.g. "Shopee sign-in for shop@example.com"')
            r = await new_link(A, tok, 'password', '', label)
            return J(201, {**r, 'secret': r['id'], 'note': 'Send the person this link to type the password. When `link ' + r['id'] + '` says done, '
                           'type it with `type … --secret ' + r['id'] + '` (Remote Chrome or the computer). You never see it; it works for 30 minutes.'})
        if sub == '/mcp' and method == 'POST':
            who = admin_only(tok, 'add MCP servers')
            auth = o.get('auth') or 'none'
            body = {'name': o.get('name'), 'url': o.get('url'), 'auth': auth, 'later': True}  # never a token here: it comes from the secure page
            r = await MP.pool_api(A, '/_/mcp', 'POST', body, T, who)
            j = json.loads(r.body)
            if r.status_code >= 400: raise ManageError(r.status_code, j.get('error') or 'The server was not added.')
            s = j['server']
            out = {'server': {k: s.get(k) for k in ('id', 'name', 'url', 'auth', 'status', 'error')}, 'tools': len(s.get('tools') or [])}
            if o.get('attach', True): out['attached'] = await attach(A, T, staff, br, s['id'], True, who)
            if auth == 'token': out['secure_link'] = await new_link(A, tok, 'mcp', s['id'], s['name'])
            if auth == 'oauth': out['sign_in_url'] = j.get('authorize_url')
            return J(201, out)
        if m := re.fullmatch(r'/mcp/(mcp_[0-9a-f]{12})(/attach|/detach|/token|/signin|/test)?', sub):
            s = await MP.coll(A).find_one({'tenant_id': T, 'id': m[1]})
            if not s: raise ManageError(404, 'That MCP server is not in this workspace (list them first).')
            act = m[2] or ''
            who = admin_only(tok, 'change MCP servers')
            if act in ('/attach', '/detach') and method == 'POST':
                return J(200, {'mcp': await attach(A, T, staff, br, s['id'], act == '/attach', who), 'note': 'Saved. It works from the next message.'})
            if act == '/token' and method == 'POST': return J(201, await new_link(A, tok, 'mcp', s['id'], s['name']))
            if act == '/signin' and method == 'POST':
                r = await MP.pool_api(A, f'/_/mcp/{s["id"]}/auth', 'POST', {}, T, who); j = json.loads(r.body)
                if r.status_code >= 400: raise ManageError(r.status_code, j.get('error') or 'Sign-in could not start.')
                return J(200, {'sign_in_url': j['authorize_url']})
            if act == '/test' and method == 'POST':
                r = await MP.pool_api(A, f'/_/mcp/{s["id"]}/test', 'POST', {}, T, who); j = json.loads(r.body)
                if r.status_code >= 400: raise ManageError(r.status_code, j.get('error') or 'Test failed.')
                sv = j['server']
                return J(200, {'server': {k: sv.get(k) for k in ('id', 'name', 'status', 'error')} | {'tools': [t.get('name') for t in sv.get('tools') or []]}})
            if act == '' and method == 'DELETE':
                r = await MP.pool_api(A, f'/_/mcp/{s["id"]}', 'DELETE', {}, T, who)
                return J(r.status_code, json.loads(r.body))
        return J(404, {'error': 'unknown manage endpoint'})
    except Exception as e:
        if type(e).__name__ in KNOWN_ERRORS: return J(getattr(e, 'code', 400) or 400, {'error': str(e), **(getattr(e, 'extra', None) or {})})
        raise


# ---------------------------------------------------------------- /api/agent/team (Alex, the Business Owner: add agents)
def is_lead(A, staff):
    b = next((x for x in A.BOTS if x['id'] == staff), None)
    return bool(b and b.get('default'))


async def team_list(A, T):
    import staff_wiring as SW
    wires = {w['staff']: w async for w in SW.W(A).find({'tenant_id': T})}
    out = []
    for b in A.BOTS:
        if A.BOT_T.get(b['id']) != T: continue
        w = wires.get(b['id']) or {}
        ch = SW.view(A, w).get('channel') if w else None
        out.append({'id': b['id'], 'name': (b.get('staffList') or [{}])[0].get('name') or b.get('name'), 'role': b.get('name'),
                    'lead': bool(b.get('default')), 'brain': bool(w.get('brain')),
                    'tools': [t for t in (w.get('brain') or {}).get('tools') or [] if t not in AUTO_IDS],
                    'telegram': ('@' + ch['bot_username']) if ch and ch.get('bot_username') else None})
    return out


async def team_api(A, req, p, method, tok):
    """/api/agent/team[/<id>/telegram]: the workspace's agents; Alex adds one when an owner or admin asks in the chat."""
    T, staff = tok['tenant_id'], tok['staff']
    J = A.J
    try:
        if not is_lead(A, staff): raise ManageError(403, 'only the Business Owner agent adds agents to the team')
        sub = p[len('/api/agent/team'):]
        if sub == '' and method == 'GET': return J(200, {'agents': await team_list(A, T)})
        o = await A.jbody(req, 30000) if method in ('POST', 'PUT') else {}
        o = o if isinstance(o, dict) else {}
        if sub == '' and method == 'POST':
            who = admin_only(tok, 'add agents')
            name, job = str(o.get('name') or '').strip()[:60], str(o.get('role') or '').strip()[:60]
            if len(name) < 2: raise ManageError(400, 'give the new agent a name (at least 2 characters)')
            r = await A.create_custom_agent(T, tok['chat']['role'], who, name)
            j = json.loads(r.body)
            if r.status_code >= 400: raise ManageError(r.status_code, j.get('error') or 'The agent was not created.')
            bid = j['bot']['id']  # the self-report key it was given is revoked unseen: Palverse runs this agent, and keys never go to a chat
            await A.BT.update_many({'bot': bid, 'revoked': False}, {'$set': {'revoked': True, 'revokedAt': now_ms()}})
            b = next(x for x in A.BOTS if x['id'] == bid)
            notes = []
            if job and job != name: await A.rename_bot(b, T, name=job)
            import staff_wiring as SW
            lead = (await SW.W(A).find_one({'tenant_id': T, 'staff': staff}) or {}).get('brain') or {}
            brain = o.get('brain') or lead.get('ref')
            tools = [str(t) for t in o.get('tools') or [] if str(t) not in AUTO_IDS]
            if bad := sorted(set(tools) & NO_SELF): notes.append(f'{", ".join(bad)} left out: only Agent Settings gives it'); tools = [t for t in tools if t not in NO_SELF]
            if brain:
                try: await wiring(A, T, bid, '/brain', 'PUT', {'id': brain, 'tools': tools}, who); notes.append('brain assigned' + (f' with tools: {", ".join(tools)}' if tools else ''))
                except ManageError as e: notes.append(f'no brain yet ({e}); assign one in Agent Settings')
            else: notes.append('no brain yet: assign one from the Brain Pool in Agent Settings')
            if isinstance(o.get('instructions'), str) and o['instructions'].strip():
                import remote_agents as RAG
                c, d = await RAG.remote(A, 'PUT', f'/agent/{T}/{bid}/instructions', {'tenant': T, 'text': o['instructions'][:20000], 'by': who})
                notes.append('instructions saved' if c == 200 else f'instructions not saved ({(d or {}).get("error") if isinstance(d, dict) else c})')
            return J(201, {'agent': {'id': bid, 'name': name, 'role': job or name}, 'notes': notes,
                           'next': f'To chat with it on Telegram: the person creates a bot with @BotFather, then run team.py telegram {bid} for a secure link to enter its token.'})
        if (m := re.fullmatch(r'/([A-Za-z0-9_-]{1,64})/telegram', sub)) and method == 'POST':
            admin_only(tok, 'connect a Telegram bot')
            if A.BOT_T.get(m[1]) != T: raise ManageError(404, 'no such agent in this workspace (list them first)')
            b = next(x for x in A.BOTS if x['id'] == m[1])
            return J(201, await new_link(A, tok, 'telegram', m[1], (b.get('staffList') or [{}])[0].get('name') or b.get('name')))
        return J(404, {'error': 'unknown team endpoint'})
    except Exception as e:
        if type(e).__name__ in KNOWN_ERRORS: return J(getattr(e, 'code', 400) or 400, {'error': str(e)})
        raise


async def ensure_indexes(A):
    await skill_log(A).create_index([('tenant_id', 1), ('name', 1)], unique=True)
    await pack_log(A).create_index([('tenant_id', 1), ('pack', 1)], unique=True)
    await links(A).create_index('hash', unique=True)
    await links(A).create_index('id', unique=True)
    await links(A).create_index('expire_at', expireAfterSeconds=0)
