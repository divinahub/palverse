"""Tool connections: what Agent Settings → Tools shows next to each tool (Connected / Connect / Disconnect).

Customer workspaces run skills on their own accounts; Palverse's own workspaces fall back to Palverse's. Where each one lives:
  buffer       tool_accounts {tenant_id, tool: 'buffer', key_enc, hint}: sent to the agent's sandbox as an MCP server, per turn
  images       vm_keys.img    (the Video Maker picture settings) with ref = the pool AI key it came from
  video-maker  vm_keys        (the Video Maker AI writer) with ref = the pool AI key it came from
  speech       vm_keys.voice  (own ElevenLabs key: Premium voices; standard voices are free)
  composio     tool_accounts {tenant_id, tool: 'composio', key_enc, hint, session_id, mcp_url}: its own Composio project (composio.py)
  email        mail_accounts  {tenant_id, staff, provider, address, user, pass_enc | oauth, imap/smtp hosts}: one mailbox per agent
AI keys (OpenAI, Gemini) live in the workspace's Brain Pool (llm_keys) and are shared by the tools that use them."""
import asyncio, base64, datetime, hashlib, json, os, re, secrets, time, urllib.error, urllib.parse, urllib.request

BUFFER_MCP = 'https://mcp.buffer.com/mcp'
LLM_PROV = {'openai': {'label': 'OpenAI', 'img': 'gpt-image-1.5', 'url': 'https://platform.openai.com/api-keys'},
            'gemini': {'label': 'Google Gemini', 'img': 'gemini-nano-banana-2.1', 'url': 'https://aistudio.google.com/apikey'},
            # pictures only (ElevenLabs Image API: Pro plan, a key with the Image & Video permission); no writing for Video Maker
            'elevenlabs': {'label': 'ElevenLabs', 'img': 'gemini-3.1-flash-image', 'url': 'https://elevenlabs.io/app/settings/api-keys', 'images_only': True}}
XI_IMAGE = 'https://api.elevenlabs.io/v1/flows/image'


def eleven_image_check(key):
    """Can this ElevenLabs key make pictures? Asks for a generation that does not exist: 404/422 means the key and permission are fine."""
    rq = urllib.request.Request(XI_IMAGE + '/check', headers={'xi-api-key': key, 'User-Agent': 'Palverse/1'})
    try:
        with urllib.request.urlopen(rq, timeout=20): return
    except urllib.error.HTTPError as e:
        if e.code == 401: raise ValueError('the key was not accepted') from None
        if e.code == 402: raise ValueError('pictures need an ElevenLabs Pro plan or above') from None
        if e.code == 403: raise ValueError('the key needs the "Image & Video" permission (ElevenLabs → API keys → edit the key)') from None
        if e.code in (404, 422): return
        raise ValueError(f'ElevenLabs answered HTTP {e.code}') from None
    except (urllib.error.URLError, OSError) as e: raise ValueError(f'ElevenLabs could not be reached ({type(e).__name__})') from None
MAIL_PROVIDERS = {
    'google': {'label': 'Google (Gmail, Workspace)', 'imap': 'imap.gmail.com', 'imap_port': 993, 'smtp': 'smtp.gmail.com', 'smtp_port': 465, 'tls': 'ssl',
               'password': 'App password', 'help': 'Google needs an app password: Google Account → Security → 2-Step Verification → App passwords.'},
    'microsoft': {'label': 'Microsoft (Outlook, Hotmail, Live, Microsoft 365)', 'imap': 'outlook.office365.com', 'imap_port': 993, 'smtp': 'smtp-mail.outlook.com',
                  'smtp_port': 587, 'tls': 'starttls', 'password': 'Password or app password',
                  'help': 'Microsoft has turned off password sign-in for most mailboxes: use Sign in with Microsoft when it is offered.'},
    'yahoo': {'label': 'Yahoo Mail', 'imap': 'imap.mail.yahoo.com', 'imap_port': 993, 'smtp': 'smtp.mail.yahoo.com', 'smtp_port': 465, 'tls': 'ssl',
              'password': 'App password', 'help': 'Yahoo needs an app password: Yahoo Account → Account security → Generate app password.'},
    'hostinger': {'label': 'Hostinger', 'imap': 'imap.hostinger.com', 'imap_port': 993, 'smtp': 'smtp.hostinger.com', 'smtp_port': 465, 'tls': 'ssl',
                  'password': 'Mailbox password', 'help': 'The password of the mailbox (Hostinger → Emails → the mailbox).'},
    'custom': {'label': 'Other (IMAP + SMTP)', 'password': 'Password', 'help': 'Your mail provider lists its IMAP and SMTP servers in its help pages.'},
}
# The self-hosted edition has no sign-in with Google or Microsoft (oauth_cfg): where a password rarely works, say what to use instead.
SELF_HELP = {'microsoft': 'Microsoft has turned off password sign-in for most mailboxes. Use the Outlook connector instead (Connectors → Email → Outlook, through Composio).',
             'google': 'Google needs an app password: Google Account → Security → 2-Step Verification → App passwords. Or use the Gmail connector (Composio).'}
OAUTH = {
    'google': {'auth': 'https://accounts.google.com/o/oauth2/v2/auth', 'token': 'https://oauth2.googleapis.com/token',
               'scope': 'openid email https://mail.google.com/', 'extra': {'access_type': 'offline', 'prompt': 'consent'}},
    'microsoft': {'auth': 'https://login.microsoftonline.com/common/oauth2/v2.0/authorize', 'token': 'https://login.microsoftonline.com/common/oauth2/v2.0/token',
                  'scope': 'openid email offline_access https://outlook.office.com/IMAP.AccessAsUser.All https://outlook.office.com/SMTP.Send',
                  'extra': {'prompt': 'select_account'}},
}
OAUTH_FILE = '/secrets/mail/oauth.json'  # {"google": {"client_id", "client_secret"}, "microsoft": {...}}: no entry, no sign-in button
EMAIL_RE = re.compile(r'^[^@\s<>"]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}$')
HOST_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.-]{1,252}$')
KEY_RE = re.compile(r'^[A-Za-z0-9._\-]{20,300}$')
ELEVEN_RE = re.compile(r'^[A-Za-z0-9_-]{16,200}$')
SEND_MODES = {'off': 'drafts only', 'approve': 'asks before each send', 'on': 'sends freely'}


class ToolError(Exception):
    def __init__(self, code, message): super().__init__(message); self.code = code


def now_ms(): return int(time.time() * 1000)
def tacc(A): return A.db.tool_accounts
def macc(A): return A.db.mail_accounts
def llm(A): return A.db.llm_keys
def states(A): return A.db.mail_oauth_states
def redirect_uri(A): return f'{A.BASE}/api/mail/oauth/callback'
def hint(v): return '…' + v[-4:]


def oauth_cfg():
    if os.environ.get('PV_EDITION', '') == 'self': return {}  # self-hosted: no Gmail / Outlook sign-in (IMAP/SMTP mailboxes; Gmail and Outlook are Connectors)
    try:
        with open(OAUTH_FILE) as fh: d = json.load(fh)
    except (OSError, ValueError): return {}
    return {k: v for k, v in (d or {}).items() if k in OAUTH and isinstance(v, dict) and v.get('client_id') and v.get('client_secret')}


# ---------------------------------------------------------------- mail connections (used by app.py's mail functions too)
def xoauth(user, token): return f'user={user}\x01auth=Bearer {token}\x01\x01'


def imap_open(box, user, password):
    import imaplib
    m = imaplib.IMAP4_SSL(box.get('imap') or 'imap.hostinger.com', int(box.get('imap_port') or 993), timeout=20)
    if box.get('_token'): m.authenticate('XOAUTH2', lambda _: xoauth(user, box['_token']).encode())
    else: m.login(user, password)
    return m


def smtp_open(box, user, password):
    """A logged-in SMTP connection: SSL (465) or STARTTLS (587), password or XOAUTH2."""
    import smtplib
    host, port = box.get('smtp') or 'smtp.hostinger.com', int(box.get('smtp_port') or 465)
    if (box.get('tls') or ('starttls' if port == 587 else 'ssl')) == 'starttls':
        sm = smtplib.SMTP(host, port, timeout=30); sm.ehlo(); sm.starttls(); sm.ehlo()
    else: sm = smtplib.SMTP_SSL(host, port, timeout=30)
    try:
        if box.get('_token'): sm.auth('XOAUTH2', lambda challenge=None: xoauth(user, box['_token']))
        else: sm.login(user, password)
    except Exception:
        try: sm.quit()
        except Exception: pass
        raise
    return sm


def login_check(box, user, password):
    """Both servers accept the login (raises ToolError with a reason the person can act on)."""
    import imaplib, smtplib
    try: imap_open(box, user, password).logout()
    except imaplib.IMAP4.error: raise ToolError(400, 'The mail server did not accept this address and password (reading mail).') from None
    except OSError as e: raise ToolError(400, f'Cannot reach the reading server {box.get("imap")}:{box.get("imap_port") or 993} ({type(e).__name__}).') from None
    try: smtp_open(box, user, password).quit()
    except smtplib.SMTPAuthenticationError: raise ToolError(400, 'Reading works, but the sending server did not accept this address and password.') from None
    except (smtplib.SMTPException, OSError) as e: raise ToolError(400, f'Reading works, but cannot use the sending server {box.get("smtp")}:{box.get("smtp_port")} ({type(e).__name__}).') from None


def box_of(d):
    """A mail_accounts row as the mailbox dict app.py's mail functions use."""
    return {'address': d['address'], 'user': d.get('user') or d['address'], 'name': d.get('name') or '', 'provider': d.get('provider'),
            'imap': d['imap'], 'imap_port': d['imap_port'], 'smtp': d['smtp'], 'smtp_port': d['smtp_port'], 'tls': d['tls'],
            'agent_send_enabled': bool(d.get('send')), 'acct': True, 'tenant_id': d['tenant_id'], 'staff': d['staff'],
            **({'pass_enc': d['pass_enc']} if d.get('pass_enc') else {}), **({'oauth': d['oauth']} if d.get('oauth') else {})}


async def mail_boxes(A, T):
    """{staff: mailbox} connected in Agent Settings (they win over the server's mailboxes.json)."""
    return {d['staff']: box_of(d) async for d in macc(A).find({'tenant_id': T})}


def token_post(url, body):
    rq = urllib.request.Request(url, data=urllib.parse.urlencode(body).encode(), method='POST',
                                headers={'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json', 'User-Agent': 'Palverse-Mail/1'})
    try:
        with urllib.request.urlopen(rq, timeout=20) as r: return json.loads(r.read(200_000))
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read(20_000))
        except ValueError: d = {}
        raise ToolError(400, str(d.get('error_description') or d.get('error') or f'HTTP {e.code}')[:300]) from None
    except (urllib.error.URLError, OSError, ValueError) as e: raise ToolError(502, f'The sign-in server could not be reached ({type(e).__name__}).') from None


async def ready(A, box):
    """The mailbox with a fresh XOAUTH2 access token in _token when it signed in with Google or Microsoft."""
    o = box.get('oauth')
    if not o: return box
    if o.get('expires', 0) - 60_000 > now_ms(): return box | {'_token': A.dec_key(o['access_enc'])}
    cfg = oauth_cfg().get(box.get('provider'))
    if not cfg: raise ToolError(503, 'Mail sign-in is not set up on this server any more. Connect the mailbox again with a password.')
    d = await asyncio.to_thread(token_post, OAUTH[box['provider']]['token'], {'grant_type': 'refresh_token', 'refresh_token': A.dec_key(o['refresh_enc']),
                                                                          'client_id': cfg['client_id'], 'client_secret': cfg['client_secret']})
    new = {**o, 'access_enc': A.enc_key(d['access_token']), 'expires': now_ms() + int(d.get('expires_in') or 3600) * 1000,
           **({'refresh_enc': A.enc_key(d['refresh_token'])} if d.get('refresh_token') else {})}
    await macc(A).update_one({'tenant_id': box['tenant_id'], 'staff': box['staff']}, {'$set': {'oauth': new}})
    return box | {'oauth': new, '_token': d['access_token']}


def mail_box_from(body, provider):
    p = MAIL_PROVIDERS[provider]
    if provider != 'custom': return {k: p[k] for k in ('imap', 'imap_port', 'smtp', 'smtp_port', 'tls')}
    try: ip, sp = int(body.get('imap_port') or 993), int(body.get('smtp_port') or 465)
    except (TypeError, ValueError): raise ToolError(400, 'Ports are numbers, e.g. 993 and 465.') from None
    imap, smtp, tls = str(body.get('imap') or '').strip(), str(body.get('smtp') or '').strip(), body.get('tls') or ('starttls' if sp == 587 else 'ssl')
    if not HOST_RE.match(imap) or not HOST_RE.match(smtp): raise ToolError(400, 'Enter the IMAP and SMTP server names, e.g. imap.example.com and smtp.example.com.')
    if not (0 < ip < 65536 and 0 < sp < 65536) or tls not in ('ssl', 'starttls'): raise ToolError(400, 'Check the ports and the sending security (SSL or STARTTLS).')
    return {'imap': imap, 'imap_port': ip, 'smtp': smtp, 'smtp_port': sp, 'tls': tls}


# ---------------------------------------------------------------- status
async def vmk(A, T): return (await A.VMK.find_one({'tenant_id': T}, {'_id': 0}) or {}) if getattr(A, 'VMK', None) is not None else {}


async def workspace_ok(A, T):
    """Which account-backed skills a customer workspace has connected (the sandbox leaves the others out)."""
    k = await vmk(A, T)
    db = getattr(A, 'db', None)
    buffer = bool(db is not None and await tacc(A).find_one({'tenant_id': T, 'tool': 'buffer'}, {'_id': 1}))
    import google_drive as GD
    drive = bool(db is not None and await GD.connected(A, T))
    data = {t: bool(db is not None and await tacc(A).find_one({'tenant_id': T, 'tool': t}, {'_id': 1})) for t in ('airtable', 'supabase', 'composio')}
    return {**data, 'drive': drive, 'buffer': buffer}


async def buffer_server(A, T):
    """The workspace's own Buffer as this turn's MCP server named buffer (the Buffer skill's server in the sandbox)."""
    d = await tacc(A).find_one({'tenant_id': T, 'tool': 'buffer'})
    return {'buffer': {'url': BUFFER_MCP, 'headers': {'Authorization': 'Bearer ' + A.dec_key(d['key_enc'])}}} if d else {}


def llm_pub(d, used=()):
    return {'id': d['id'], 'name': d['name'], 'provider': d['provider'], 'label': LLM_PROV[d['provider']]['label'], 'hint': d.get('hint') or '',
            'used_by': sorted(used), 'created': d.get('created')}


async def llm_list(A, T):
    k = await vmk(A, T)
    used = {}
    if (k.get('img') or {}).get('ref'): used.setdefault(k['img']['ref'], set()).add('Images')
    if k.get('ref') and k.get('key'): used.setdefault(k['ref'], set()).add('Video Maker')
    return [llm_pub(d, used.get(d['id'], ())) async for d in llm(A).find({'tenant_id': T}).sort('created', 1)]


async def status(A, T, staff, own):
    """{tool: {state, detail, ...}} for the Tools list. own: a customer workspace (its own accounts only).
    state: connected | not_connected | palverse (Palverse's account, our workspaces) | free (works without one) | soon."""
    k, keys = await vmk(A, T), {d['id']: d async for d in llm(A).find({'tenant_id': T})}
    pal = lambda detail: {'state': 'palverse', 'detail': detail}
    out = {}
    b = await tacc(A).find_one({'tenant_id': T, 'tool': 'buffer'})
    out['buffer'] = {'state': 'connected', 'detail': 'Buffer API key ' + b['hint']} if b else pal("Palverse's Buffer") if not own else {'state': 'not_connected', 'detail': 'Your Buffer API key'}
    if staff:
        d = await macc(A).find_one({'tenant_id': T, 'staff': staff})
        file_box = (A.mail_cfg().get(T) or {}).get(staff) if hasattr(A, 'mail_cfg') else None
        box = box_of(d) if d else file_box
        prefs = await A.mail_settings(T, staff, box) if box and hasattr(A, 'mail_settings') else {}
        mode, name = prefs.get('send_mode') or ('on' if d and d.get('send') else 'off'), prefs.get('from_name') or ''
        extra = {'from_name': name, 'send_mode': mode, 'settings': True}
        detail = f"{(box or {}).get('address')} · as “{name}” · {SEND_MODES[mode]}"
        out['email'] = ({'state': 'connected', 'detail': detail, 'provider': d.get('provider'), **extra} if d
                        else {'state': 'palverse', 'detail': detail + ' (set up by Palverse)', **extra} if file_box
                        else {'state': 'not_connected', 'detail': 'A mailbox for this agent'})
    import google_drive as GD
    out['drive'] = await GD.status(A, T)  # no Palverse fallback: every workspace connects its own Google account
    import data_tools as DT
    out |= await DT.status(A, T)  # Airtable, Supabase: the workspace's own
    c = await tacc(A).find_one({'tenant_id': T, 'tool': 'composio'})  # no Palverse fallback: every workspace uses its own Composio project
    out['composio'] = ({'state': 'connected', 'detail': 'Composio API key ' + c['hint'] + ' · apps shared by all agents', 'apps': True} if c
                       else {'state': 'not_connected', 'detail': 'Your Composio API key: Gmail, Slack, GitHub, Notion and hundreds more apps'})
    out['remote-chrome'] = {'state': 'free', 'connect': False,  # nothing to connect: Palverse runs it; the page shows no Connect button
                            'detail': 'Palverse Chrome · one at a time per workspace · each agent keeps its own sign-ins'}
    return out


def ok_for_skills(acct):
    """skill -> connected? from status() (what a customer's sandbox may run)."""
    return {t: v['state'] in ('connected', 'palverse', 'free') for t, v in acct.items()}


# ---------------------------------------------------------------- API (owner/admin, through staff_wiring.settings)
async def connect(A, T, staff, tool, body, email):
    if tool == 'buffer':
        key = str(body.get('key') or '').strip()
        if not re.fullmatch(r'[!-~]{16,500}', key): raise ToolError(400, 'Paste your Buffer API key (Buffer → Settings → API).')
        import mcp_pool as MP
        try: await asyncio.to_thread(MP.list_tools, BUFFER_MCP, {'Authorization': 'Bearer ' + key})
        except PermissionError: raise ToolError(400, 'Buffer did not accept this API key.') from None
        except MP.McpError as e: raise ToolError(502, f'Buffer could not be checked: {e}') from None
        await tacc(A).update_one({'tenant_id': T, 'tool': 'buffer'}, {'$set': {'key_enc': A.enc_key(key), 'hint': hint(key), 'updated': now_ms(), 'by': email}}, upsert=True)
        return 'Buffer connected.'
    if tool == 'email':
        if not staff: raise ToolError(400, 'Choose the agent first.')
        provider = body.get('provider')
        if provider not in MAIL_PROVIDERS: raise ToolError(400, 'Choose your mail provider.')
        address, password = str(body.get('address') or '').strip(), str(body.get('password') or '')
        if not EMAIL_RE.match(address): raise ToolError(400, 'Enter the email address of the mailbox.')
        if not 1 <= len(password) <= 300: raise ToolError(400, f'Enter the {MAIL_PROVIDERS[provider]["password"].lower()}.')
        user = str(body.get('user') or '').strip() or address
        hosts = mail_box_from(body, provider)
        await asyncio.to_thread(login_check, hosts, user, password)
        sender_name(A, body)  # a bad name fails before the login test
        await save_mailbox(A, T, staff, {'provider': provider, 'address': address, 'user': user, 'pass_enc': A.enc_key(password), **hosts}, body, email)
        return f'{address} connected.'
    if tool == 'composio':
        import composio as CP
        try: return await CP.save_key(A, T, body.get('key'), email, hint)
        except CP.ComposioError as e: raise ToolError(e.code, str(e)) from None
    if tool in ('airtable', 'supabase'):
        import data_tools as DT
        try: return await DT.connect(A, T, tool, body, email)
        except DT.DataError as e: raise ToolError(400 if e.code in (401, 403, 404) else e.code, str(e)) from None
    raise ToolError(404, 'This tool has nothing to connect.')


def send_mode(body):
    m = body.get('send_mode')
    return m if m in SEND_MODES else 'on' if body.get('send') is True else 'off'


def sender_name(A, body):
    """The sender name typed in the form ('' = keep / default), checked by the same rules as Palverse → Mailbox."""
    name = re.sub(r'\s+', ' ', str(body.get('name') or body.get('from_name') or '')).strip()
    if name and hasattr(A, 'mail_name_check') and (why := A.mail_name_check(name)): raise ToolError(400, 'Sender name not accepted: ' + '; '.join(why) + '.')
    return name[:80]


async def save_prefs(A, T, staff, name, mode, email):
    if getattr(A, 'MSET', None) is None: return
    await A.MSET.update_one({'tenant_id': T, 'staff': staff}, {'$set': {'tenant_id': T, 'staff': staff, 'send_mode': mode, **({'from_name': name} if name else {}),
                                                                         'updated': now_ms(), 'updated_by': email}}, upsert=True)


async def save_mailbox(A, T, staff, acct, body, email):
    name, mode = sender_name(A, body), send_mode(body)
    await macc(A).update_one({'tenant_id': T, 'staff': staff}, {'$set': {**acct, 'name': name, 'send': mode == 'on', 'updated': now_ms(), 'by': email},
                                                                 '$unset': {k: '' for k in ('pass_enc', 'oauth') if k not in acct}}, upsert=True)
    await save_prefs(A, T, staff, name, mode, email)
    import staff_wiring as SW
    SW.announce(A, T, staff, f"📧 Connected the mailbox {acct.get('address') or acct.get('user') or ''}".strip(), email)  # told in its chats


async def mail_prefs(A, T, staff, body, email):
    """the ☰ menu → Connectors → Email → Settings: sender name and how the agent may send."""
    box = (await mail_boxes(A, T)).get(staff) or ((A.mail_cfg().get(T) or {}).get(staff) if hasattr(A, 'mail_cfg') else None)
    if not box: raise ToolError(404, 'Connect a mailbox first.')
    if body.get('send_mode') not in SEND_MODES: raise ToolError(400, 'Choose how the agent may send.')
    name = sender_name(A, body)
    if not name: raise ToolError(400, 'Enter the sender name people see.')
    await save_prefs(A, T, staff, name, body['send_mode'], email)
    await macc(A).update_one({'tenant_id': T, 'staff': staff}, {'$set': {'send': body['send_mode'] == 'on'}})
    return 'Email settings saved.'


async def disconnect(A, T, staff, tool, email=None):
    if tool == 'buffer': await tacc(A).delete_one({'tenant_id': T, 'tool': 'buffer'})
    elif tool == 'email' and staff:
        if (await macc(A).delete_one({'tenant_id': T, 'staff': staff})).deleted_count:
            import staff_wiring as SW
            SW.announce(A, T, staff, '📭 Disconnected the mailbox', email)
    elif tool == 'drive':
        import google_drive as GD
        await GD.disconnect(A, T)
    elif tool in ('airtable', 'supabase'): await tacc(A).delete_one({'tenant_id': T, 'tool': tool})
    elif tool == 'composio':
        import composio as CP
        await CP.forget(A, T)
    else: raise ToolError(404, 'This tool has nothing to disconnect.')
    return 'Disconnected.'


async def start_oauth(A, T, staff, body, email):
    provider = body.get('provider')
    cfg = oauth_cfg().get(provider)
    if provider not in OAUTH or not cfg: raise ToolError(503, 'Sign-in with this provider is not set up yet. Use an app password instead.')
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    await states(A).insert_one({'state': state, 'verifier': verifier, 'tenant_id': T, 'staff': staff, 'provider': provider, 'email': email,
                                'name': sender_name(A, body), 'send_mode': send_mode(body), 'created': now_ms(),
                                'expire_at': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=15)})
    o = OAUTH[provider]
    q = {'client_id': cfg['client_id'], 'response_type': 'code', 'redirect_uri': redirect_uri(A), 'scope': o['scope'], 'state': state,
         'code_challenge': base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode(), 'code_challenge_method': 'S256', **o['extra']}
    return o['auth'] + '?' + urllib.parse.urlencode(q)


def page(title, text, ok):
    esc = lambda v: str(v).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    return (f'<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>{esc(title)}</title>'
            f'<body style="font:16px system-ui;padding:40px;background:#0b1220;color:#eef"><h1 style="color:{"#2e7d4f" if ok else "#a33"}">{esc(title)}</h1><p>{esc(text)}</p>'
            '<p>You can close this tab and go back to Palverse.</p><script>try{localStorage.setItem("pv-mail-auth",Date.now())}catch(e){}'
            + ('setTimeout(function(){window.close()},1500)' if ok else '') + '</script></body>').encode()


def id_email(id_token):
    """The signed-in address from the id_token the token endpoint just returned over TLS."""
    try:
        part = id_token.split('.')[1]
        claims = json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))
    except (AttributeError, IndexError, ValueError): return ''
    v = claims.get('email') or claims.get('preferred_username') or ''
    return v if EMAIL_RE.match(v) else ''


async def oauth_callback(A, req):
    """GET /api/mail/oauth/callback?code&state: no Palverse session needed; the one-time state binds workspace, agent and provider."""
    q = dict(req.query_params); html = {'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store'}
    st = await states(A).find_one_and_delete({'state': q['state']}) if isinstance(q.get('state'), str) and q['state'] else None
    if not st: return A.send(400, page('Sign-in failed', 'This sign-in link expired or was already used. Start again from Palverse.', False), html)
    if q.get('error') or not q.get('code'):
        return A.send(400, page('Sign-in cancelled', str(q.get('error_description') or q.get('error') or 'No code came back.')[:200], False), html)
    prov, cfg = st['provider'], oauth_cfg().get(st['provider'])
    if not cfg: return A.send(503, page('Sign-in failed', 'Sign-in with this provider is not set up on this server.', False), html)
    try:
        d = await asyncio.to_thread(token_post, OAUTH[prov]['token'], {'grant_type': 'authorization_code', 'code': q['code'], 'redirect_uri': redirect_uri(A),
                                                                     'client_id': cfg['client_id'], 'client_secret': cfg['client_secret'], 'code_verifier': st['verifier']})
        address = id_email(d.get('id_token') or '')
        if not address or not d.get('refresh_token'): raise ToolError(400, 'The provider did not return the mailbox address and a lasting sign-in. Try again.')
        hosts = mail_box_from({}, prov)
        await asyncio.to_thread(login_check, {**hosts, '_token': d['access_token']}, address, '')
    except ToolError as e: return A.send(400, page('Sign-in failed', str(e), False), html)
    oauth = {'access_enc': A.enc_key(d['access_token']), 'refresh_enc': A.enc_key(d['refresh_token']), 'expires': now_ms() + int(d.get('expires_in') or 3600) * 1000}
    await save_mailbox(A, st['tenant_id'], st['staff'], {'provider': prov, 'address': address, 'user': address, 'oauth': oauth, **hosts}, st, st['email'])
    return A.send(200, page(f'{address} connected', 'The agent can now read this mailbox; sending: ' + SEND_MODES[send_mode(st)] + '.', True), html)


async def api(A, req, sub, method, body, T, staff, email, own):
    """/<staff>/connections[/<tool>[/oauth]] under /api/wiring."""
    parts = [x for x in sub.split('/') if x][1:]
    if not parts and method == 'GET':
        cfg = oauth_cfg()
        return A.J(200, {'tools': await status(A, T, staff, own), 'llm': await llm_list(A, T),
                         'mail_providers': [{'id': k, 'label': v['label'], 'password': v['password'], 'help': SELF_HELP.get(k, v['help']) if getattr(A, 'SELF_HOSTED', False) else v['help'],
                                             'signin': k in cfg} for k, v in MAIL_PROVIDERS.items()]})
    if parts[:1] == ['drive'] and getattr(A, 'SELF_HOSTED', False): return A.J(404, {'error': 'Google Drive is a Connector here (the ☰ menu → Connectors).'})
    if parts == ['drive', 'oauth'] and method == 'POST':
        import google_drive as GD
        try: return A.J(200, {'authorize_url': await GD.start(A, T, email)})
        except GD.DriveError as e: raise ToolError(e.code, str(e)) from None
    if parts[:1] == ['composio'] and len(parts) > 1:  # Composio -> Apps: connected apps, the app list, a sign-in link, disconnect
        import composio as CP
        try:
            if parts == ['composio', 'apps'] and method == 'GET': return A.J(200, {'apps': await CP.accounts(A, T)})
            if parts == ['composio', 'catalog'] and method == 'GET': return A.J(200, {'groups': await CP.catalog(A, T), 'composio': bool(await CP.row(A, T)),  # the ☰ menu -> Connectors
                                                                               'connect': CP.connect_pub(await CP.connect_server(A, T))})  # Sign in with Composio
            if parts == ['composio', 'signin'] and method == 'POST': return A.J(200, {'url': await CP.connect_signin(A, T, email)})
            if parts == ['composio', 'signin'] and method == 'DELETE': await CP.connect_off(A, T); return A.J(200, {'ok': True, 'note': 'Signed out of Composio.'})
            if parts == ['composio', 'toolkits'] and method == 'POST': return A.J(200, {'toolkits': await CP.toolkits(A, T, body.get('q'))})
            if parts == ['composio', 'link'] and method == 'POST': return A.J(200, {'url': await CP.link(A, T, body.get('toolkit'))})
            if len(parts) == 3 and parts[1] == 'apps' and method == 'DELETE':
                note = await CP.disconnect(A, T, parts[2]); return A.J(200, {'note': note, 'apps': await CP.accounts(A, T)})
        except CP.ComposioError as e: raise ToolError(e.code, str(e)) from None
        return A.J(405, {'error': 'Not allowed.'})
    if parts == ['email', 'settings'] and method == 'PUT':
        note = await mail_prefs(A, T, staff, body, email)
        return A.J(200, {'note': note, 'tools': await status(A, T, staff, own), 'llm': await llm_list(A, T)})
    if parts == ['email', 'oauth'] and getattr(A, 'SELF_HOSTED', False): return A.J(404, {'error': 'Gmail and Outlook are Connectors here (the ☰ menu → Connectors).'})
    if len(parts) == 2 and parts == ['email', 'oauth'] and method == 'POST':
        return A.J(200, {'authorize_url': await start_oauth(A, T, staff, body, email)})
    if len(parts) == 1 and method == 'PUT': note = await connect(A, T, staff, parts[0], body, email)
    elif len(parts) == 1 and method == 'DELETE': note = await disconnect(A, T, staff, parts[0], email)
    else: return A.J(405, {'error': 'Not allowed.'})
    return A.J(200, {'note': note, 'tools': await status(A, T, staff, own), 'llm': await llm_list(A, T)})


async def llm_api(A, req, sub, method, body, T, email):
    """/_/llm[/<id>]: the workspace's AI keys in its Brain Pool."""
    m = re.fullmatch(r'/(llm_[0-9a-f]{16})', sub)
    if not sub and method == 'GET': return A.J(200, {'keys': await llm_list(A, T)})
    if not sub and method == 'POST':
        prov, name, key = body.get('provider'), str(body.get('name') or '').strip(), str(body.get('key') or '').strip()
        if prov not in LLM_PROV: raise ToolError(400, 'Choose OpenAI, Google Gemini or ElevenLabs.')
        if not 1 <= len(name) <= 80: raise ToolError(400, 'Give the key a name of up to 80 characters.')
        if not KEY_RE.match(key): raise ToolError(400, f'That does not look like a {LLM_PROV[prov]["label"]} API key.')
        if await llm(A).count_documents({'tenant_id': T}) >= 20: raise ToolError(409, 'A workspace keeps up to 20 AI keys.')
        try: await asyncio.to_thread(eleven_image_check, key) if prov == 'elevenlabs' else await asyncio.to_thread(A.vm_models, prov, key)
        except ValueError as e: raise ToolError(400, f'{LLM_PROV[prov]["label"]} did not accept this key: {e}') from None
        d = {'id': 'llm_' + secrets.token_hex(8), 'tenant_id': T, 'name': name, 'provider': prov, 'key_enc': A.enc_key(key), 'hint': hint(key), 'created': now_ms(), 'by': email}
        await llm(A).insert_one(d)
        return A.J(201, {'key': llm_pub(d), 'keys': await llm_list(A, T)})
    if m and method == 'DELETE':
        k = await vmk(A, T)
        if m[1] in ((k.get('img') or {}).get('ref'), k.get('ref')): raise ToolError(409, 'Disconnect Images and Video Maker from this key first (Agent Settings → Tools).')
        await llm(A).delete_one({'tenant_id': T, 'id': m[1]})
        return A.J(200, {'keys': await llm_list(A, T)})
    return A.J(404, {'error': 'AI key not found.'})


async def ensure_indexes(A):
    await tacc(A).create_index([('tenant_id', 1), ('tool', 1)], unique=True)
    await macc(A).create_index([('tenant_id', 1), ('staff', 1)], unique=True)
    await llm(A).create_index([('tenant_id', 1), ('id', 1)], unique=True)
    await states(A).create_index('state', unique=True)
    await states(A).create_index('expire_at', expireAfterSeconds=0)
    import google_drive as GD
    await GD.ensure_indexes(A)
    await A.db.mail_approvals.create_index('id', unique=True)  # emails waiting for Approve in the chat (app.mail_ask)
    await A.db.mail_approvals.create_index('expire_at', expireAfterSeconds=0)
