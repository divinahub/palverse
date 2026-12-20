"""Google Drive, Docs and Sheets for a workspace's agents (docs/google-drive.md).

One Google account per workspace: an owner or admin signs in under the ☰ menu → Connectors → Google Drive (OAuth 2 with PKCE,
offline access). Palverse keeps the tokens (encrypted, in tool_accounts {tenant_id, tool: 'drive'}) and calls Google for the agent;
the agent's Drive skill reaches this API only with a per-turn skill token (scope 'drive'), never with the Google tokens.

The Google OAuth client is the one in /secrets/mail/oauth.json under "google" (shared with email sign-in). While the app stays in
Google's "Testing" status there is no verification: only the test users added in Google Cloud can sign in, Google shows an
"unverified app" screen, and sign-ins expire after 7 days (the Connections row then says Reconnect)."""
import asyncio, base64, datetime, hashlib, json, re, secrets, time, urllib.error, urllib.parse, urllib.request
import tool_accounts as TA

SCOPES = 'openid email https://www.googleapis.com/auth/drive https://www.googleapis.com/auth/documents https://www.googleapis.com/auth/spreadsheets'
AUTH, TOKEN, REVOKE = 'https://accounts.google.com/o/oauth2/v2/auth', 'https://oauth2.googleapis.com/token', 'https://oauth2.googleapis.com/revoke'
DRIVE, UPLOAD = 'https://www.googleapis.com/drive/v3/files', 'https://www.googleapis.com/upload/drive/v3/files'
DOCS, SHEETS = 'https://docs.googleapis.com/v1/documents', 'https://sheets.googleapis.com/v4/spreadsheets'
DOC, SHEET, FOLDER = 'application/vnd.google-apps.document', 'application/vnd.google-apps.spreadsheet', 'application/vnd.google-apps.folder'
KIND = {'doc': DOC, 'sheet': SHEET, 'folder': FOLDER, 'slides': 'application/vnd.google-apps.presentation', 'pdf': 'application/pdf'}
FIELDS = 'id,name,mimeType,modifiedTime,size,webViewLink,parents,owners(emailAddress),trashed'
ID_RE = re.compile(r'^[A-Za-z0-9_-]{10,200}$')
MAX_TEXT, MAX_CELLS = 1_000_000, 20_000


class DriveError(Exception):
    def __init__(self, code, message): super().__init__(message); self.code = code


def now_ms(): return int(time.time() * 1000)
def acc(A): return A.db.tool_accounts
def states(A): return A.db.drive_oauth_states
def redirect_uri(A): return f'{A.BASE}/api/drive/oauth/callback'
def client(): return TA.oauth_cfg().get('google')
def short(d): return {k: d.get(k) for k in ('id', 'name', 'mimeType', 'modifiedTime', 'size', 'webViewLink', 'parents') if d.get(k) is not None}


# ---------------------------------------------------------------- Google HTTP (blocking; run in a thread)
def g(method, url, token, body=None, raw=None, ctype=None, want_bytes=False, limit=8_000_000):
    h = {'Authorization': 'Bearer ' + token, 'User-Agent': 'Palverse-Drive/1'}
    data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
    if data is not None: h['Content-Type'] = ctype or 'application/json'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=h), timeout=60) as r:
            out = r.read(limit + 1)
            if len(out) > limit: raise DriveError(413, f'The file is larger than {limit // 1_000_000} MB.')
            return out if want_bytes else json.loads(out or b'{}')
    except urllib.error.HTTPError as e:
        try: msg = (json.loads(e.read(20_000)).get('error') or {}).get('message') or ''
        except (ValueError, AttributeError): msg = ''
        if e.code == 401: raise DriveError(409, 'The Google Drive sign-in expired. An owner or admin reconnects it in the ☰ menu → Connectors → Google Drive.') from None
        if e.code == 404: raise DriveError(404, 'Not found, or not shared with the connected Google account.') from None
        raise DriveError(e.code if e.code in (400, 403, 429) else 502, f'Google answered {e.code}: {msg[:300]}' if msg else f'Google answered HTTP {e.code}.') from None
    except (urllib.error.URLError, OSError) as e: raise DriveError(502, f'Google could not be reached ({type(e).__name__}).') from None


# ---------------------------------------------------------------- connection
async def start(A, T, email):
    c = client()
    if not c: raise DriveError(503, 'Google sign-in is not set up on this server yet (Palverse adds the Google OAuth client).')
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    await states(A).insert_one({'state': state, 'verifier': verifier, 'tenant_id': T, 'email': email, 'created': now_ms(),
                                'expire_at': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=15)})
    q = {'client_id': c['client_id'], 'response_type': 'code', 'redirect_uri': redirect_uri(A), 'scope': SCOPES, 'state': state,
         'access_type': 'offline', 'prompt': 'consent', 'include_granted_scopes': 'true',
         'code_challenge': base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode(), 'code_challenge_method': 'S256'}
    return AUTH + '?' + urllib.parse.urlencode(q)


def page(title, text, ok):
    esc = lambda v: str(v).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    return (f'<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>{esc(title)}</title>'
            f'<body style="font:16px system-ui;padding:40px;background:#0b1220;color:#eef"><h1 style="color:{"#2e7d4f" if ok else "#a33"}">{esc(title)}</h1><p>{esc(text)}</p>'
            '<p>You can close this tab and go back to Palverse.</p><script>try{localStorage.setItem("pv-drive-auth",Date.now())}catch(e){}'
            + ('setTimeout(function(){window.close()},1500)' if ok else '') + '</script></body>').encode()


async def callback(A, req):
    """GET /api/drive/oauth/callback?code&state (no Palverse session: the one-time state binds the workspace)."""
    q = dict(req.query_params); html = {'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store'}
    st = await states(A).find_one_and_delete({'state': q['state']}) if isinstance(q.get('state'), str) and q['state'] else None
    if not st: return A.send(400, page('Sign-in failed', 'This sign-in link expired or was already used. Start again from Palverse.', False), html)
    if q.get('error') or not q.get('code'):
        why = str(q.get('error_description') or q.get('error') or 'No code came back.')
        if q.get('error') == 'access_denied': why = 'Access was not granted. If Google said the app is in testing, ask Palverse to add your Google account as a tester.'
        return A.send(400, page('Sign-in cancelled', why[:300], False), html)
    c = client()
    if not c: return A.send(503, page('Sign-in failed', 'Google sign-in is not set up on this server.', False), html)
    try:
        d = await asyncio.to_thread(TA.token_post, TOKEN, {'grant_type': 'authorization_code', 'code': q['code'], 'redirect_uri': redirect_uri(A),
                                                           'client_id': c['client_id'], 'client_secret': c['client_secret'], 'code_verifier': st['verifier']})
    except TA.ToolError as e: return A.send(400, page('Sign-in failed', str(e), False), html)
    granted = set(str(d.get('scope') or '').split())
    missing = [s.rsplit('/', 1)[-1] for s in SCOPES.split() if s.startswith('https://') and s not in granted]
    if missing: return A.send(400, page('Sign-in incomplete', 'Tick every box on Google\'s screen (Drive, Docs and Sheets) and connect again. Missing: ' + ', '.join(missing), False), html)
    if not d.get('refresh_token'): return A.send(400, page('Sign-in failed', 'Google did not give lasting access. Connect again.', False), html)
    address = TA.id_email(d.get('id_token') or '') or 'Google account'
    await acc(A).update_one({'tenant_id': st['tenant_id'], 'tool': 'drive'}, {'$set': {
        'account': address, 'refresh_enc': A.enc_key(d['refresh_token']), 'access_enc': A.enc_key(d['access_token']),
        'expires': now_ms() + int(d.get('expires_in') or 3600) * 1000, 'expired': False, 'connected': now_ms(), 'by': st['email']}}, upsert=True)
    return A.send(200, page(f'Google Drive connected ({address})', 'Agents with the Drive tool can now work with this account\'s Drive, Docs and Sheets.', True), html)


async def token(A, T):
    """A fresh access token for the workspace's Google account (raises DriveError 409 when it must be reconnected)."""
    d = await acc(A).find_one({'tenant_id': T, 'tool': 'drive'})
    if not d or d.get('expired'): raise DriveError(409, 'Google Drive is not connected' + (' any more (Google ends test sign-ins after 7 days)' if d else '')
                                                 + '. An owner or admin connects it in the ☰ menu → Connectors → Google Drive.')
    if d.get('expires', 0) - 60_000 > now_ms(): return A.dec_key(d['access_enc'])
    c = client()
    if not c: raise DriveError(503, 'Google sign-in is not set up on this server any more.')
    try:
        r = await asyncio.to_thread(TA.token_post, TOKEN, {'grant_type': 'refresh_token', 'refresh_token': A.dec_key(d['refresh_enc']),
                                                           'client_id': c['client_id'], 'client_secret': c['client_secret']})
    except TA.ToolError as e:
        if e.code == 400:  # invalid_grant: revoked, or a Testing-mode sign-in older than 7 days
            await acc(A).update_one({'_id': d['_id']}, {'$set': {'expired': True}})
            raise DriveError(409, 'The Google Drive sign-in expired (Google ends test sign-ins after 7 days). An owner or admin reconnects it in the ☰ menu → Connectors → Google Drive.') from None
        raise DriveError(502, str(e)) from None
    await acc(A).update_one({'_id': d['_id']}, {'$set': {'access_enc': A.enc_key(r['access_token']), 'expires': now_ms() + int(r.get('expires_in') or 3600) * 1000}})
    return r['access_token']


async def status(A, T):
    d = await acc(A).find_one({'tenant_id': T, 'tool': 'drive'})
    if not d: return {'state': 'not_connected', 'detail': 'A Google account for Drive, Docs and Sheets', 'signin': bool(client())}
    if d.get('expired'): return {'state': 'not_connected', 'detail': f"{d.get('account')}: sign-in expired, reconnect (Google ends test sign-ins after 7 days)", 'signin': bool(client()), 'expired': True}
    days = max(0, 7 - (now_ms() - d.get('connected', now_ms())) // 86_400_000)
    return {'state': 'connected', 'detail': f"{d.get('account')} · reconnect within {days} day{'s' if days != 1 else ''} (Google test sign-ins last 7 days)", 'signin': bool(client())}


async def connected(A, T):
    d = await acc(A).find_one({'tenant_id': T, 'tool': 'drive'}, {'expired': 1})
    return bool(d and not d.get('expired'))


async def disconnect(A, T):
    d = await acc(A).find_one({'tenant_id': T, 'tool': 'drive'})
    if d and d.get('refresh_enc'):
        try: await asyncio.to_thread(TA.token_post, REVOKE, {'token': A.dec_key(d['refresh_enc'])})  # Google forgets the grant too
        except TA.ToolError: pass
    await acc(A).delete_one({'tenant_id': T, 'tool': 'drive'})


# ---------------------------------------------------------------- what the agent can do (blocking helpers)
def esc_q(v): return str(v).replace('\\', '\\\\').replace("'", "\\'")


def list_files(tok, q='', folder='', kind='', page_token='', size=25):
    parts = ['trashed = false']
    if q: parts.append(f"(name contains '{esc_q(q)}' or fullText contains '{esc_q(q)}')")
    if folder: parts.append(f"'{esc_q(folder)}' in parents")
    if kind in KIND: parts.append(f"mimeType = '{KIND[kind]}'")
    params = {'q': ' and '.join(parts), 'pageSize': size, 'fields': f'nextPageToken,files({FIELDS})', 'orderBy': 'modifiedTime desc',
              'supportsAllDrives': 'true', 'includeItemsFromAllDrives': 'true', **({'pageToken': page_token} if page_token else {})}
    r = g('GET', DRIVE + '?' + urllib.parse.urlencode(params), tok)
    return {'files': [short(f) for f in r.get('files') or []], 'next_page': r.get('nextPageToken')}


def meta(tok, fid): return short(g('GET', f'{DRIVE}/{fid}?fields={FIELDS}&supportsAllDrives=true', tok))


def text_of(tok, fid):
    m = meta(tok, fid); mt = m.get('mimeType', '')
    if mt == DOC or mt == 'application/vnd.google-apps.presentation': raw = g('GET', f'{DRIVE}/{fid}/export?mimeType=text%2Fplain', tok, want_bytes=True)
    elif mt == SHEET: raw = g('GET', f'{DRIVE}/{fid}/export?mimeType=text%2Fcsv', tok, want_bytes=True)  # the first tab; use sheet-get for others
    elif mt.startswith('text/') or mt in ('application/json', 'application/xml', 'text/csv'):
        raw = g('GET', f'{DRIVE}/{fid}?alt=media&supportsAllDrives=true', tok, want_bytes=True, limit=2_000_000)
    else: raise DriveError(415, f'{m.get("name")} is a {mt} file; only Docs, Sheets, Slides and text files can be read as text.')
    return {**m, 'text': raw.decode('utf-8', 'replace')[:MAX_TEXT]}


def upload(tok, name, text, folder='', mime='text/plain', convert=''):
    meta_ = {'name': name, **({'parents': [folder]} if folder else {}), **({'mimeType': KIND[convert]} if convert in ('doc', 'sheet') else {})}
    bnd = 'pv' + secrets.token_hex(12)
    body = (f'--{bnd}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta_)}\r\n--{bnd}\r\nContent-Type: {mime}; charset=UTF-8\r\n\r\n').encode() + text.encode() + f'\r\n--{bnd}--'.encode()
    return short(g('POST', f'{UPLOAD}?uploadType=multipart&supportsAllDrives=true&fields={FIELDS}', tok, raw=body, ctype=f'multipart/related; boundary={bnd}'))


def create(tok, name, kind, folder=''):
    return short(g('POST', f'{DRIVE}?supportsAllDrives=true&fields={FIELDS}', tok, {'name': name, 'mimeType': KIND[kind], **({'parents': [folder]} if folder else {})}))


def update(tok, fid, name='', move_to='', trash=False):
    params = {'supportsAllDrives': 'true', 'fields': FIELDS}
    if move_to:
        params |= {'addParents': move_to, 'removeParents': ','.join(meta(tok, fid).get('parents') or [])}
    body = {**({'name': name} if name else {}), **({'trashed': True} if trash else {})}
    return short(g('PATCH', f'{DRIVE}/{fid}?' + urllib.parse.urlencode(params), tok, body))


def doc_append(tok, fid, text):
    g('POST', f'{DOCS}/{fid}:batchUpdate', tok, {'requests': [{'insertText': {'text': text, 'endOfSegmentLocation': {}}}]})
    return meta(tok, fid)


def doc_replace(tok, fid, find, repl, match_case=False):
    r = g('POST', f'{DOCS}/{fid}:batchUpdate', tok, {'requests': [{'replaceAllText': {'containsText': {'text': find, 'matchCase': match_case}, 'replaceText': repl}}]})
    return {'replaced': sum(int((x.get('replaceAllText') or {}).get('occurrencesChanged') or 0) for x in r.get('replies') or [])}


def sheet_info(tok, fid):
    r = g('GET', f'{SHEETS}/{fid}?fields=properties.title,spreadsheetUrl,sheets.properties(sheetId,title,hidden,gridProperties(rowCount,columnCount,frozenRowCount,frozenColumnCount))', tok)
    return {'title': (r.get('properties') or {}).get('title'), 'url': r.get('spreadsheetUrl'),
            'tabs': [{'title': s['properties'].get('title'), 'sheetId': s['properties'].get('sheetId', 0), **({'hidden': True} if s['properties'].get('hidden') else {}),
                      **(s['properties'].get('gridProperties') or {})} for s in r.get('sheets') or []]}


def cells(values):
    if not isinstance(values, list) or not all(isinstance(r, list) for r in values): raise DriveError(400, 'values must be a list of rows, each a list of cells.')
    if sum(len(r) for r in values) > MAX_CELLS: raise DriveError(400, f'At most {MAX_CELLS} cells at a time.')
    return [[c if isinstance(c, (int, float, bool)) or c is None else str(c) for c in r] for r in values]


def sheet_get(tok, fid, rng): return g('GET', f'{SHEETS}/{fid}/values/{urllib.parse.quote(rng, safe="")}?valueRenderOption=FORMATTED_VALUE', tok)


def sheet_put(tok, fid, rng, values):
    return g('PUT', f'{SHEETS}/{fid}/values/{urllib.parse.quote(rng, safe="")}?valueInputOption=USER_ENTERED', tok, {'range': rng, 'values': cells(values)})


def sheet_append(tok, fid, rng, values):
    r = g('POST', f'{SHEETS}/{fid}/values/{urllib.parse.quote(rng, safe="")}:append?valueInputOption=USER_ENTERED&insertDataOption=INSERT_ROWS', tok, {'values': cells(values)})
    return r.get('updates') or {}


# ---------------------------------------------------------------- agent API: /api/drive/... (skill token, scope 'drive')
def s_(v, n): return str(v or '')[:n]


async def agent_api(A, req, p, method, T, staff=None, chat=None):
    """staff, chat: the skill token's agent and the chat its turn came from (for approvals and the change log)."""
    parts = [x for x in p.split('/')[3:] if x]
    o = (await A.jbody(req, 2_500_000) or {}) if method in ('POST', 'PUT', 'PATCH') else {}
    if not isinstance(o, dict): return A.J(400, {'error': 'Send a JSON object.'})
    q = req.query_params
    try:
        tok = await token(A, T)
        run = lambda f, *a: asyncio.to_thread(f, tok, *a)
        if any(not ID_RE.match(x) for x in parts[1:2]): return A.J(400, {'error': 'That is not a Google file id.'})
        if not parts and method == 'GET':
            d = await acc(A).find_one({'tenant_id': T, 'tool': 'drive'}, {'account': 1})
            return A.J(200, {'account': (d or {}).get('account')})
        if parts == ['files'] and method == 'GET':
            try: size = min(100, max(1, int(q.get('size') or 25)))
            except ValueError: size = 25
            return A.J(200, await run(list_files, s_(q.get('q'), 200), s_(q.get('folder'), 200), s_(q.get('type'), 10), s_(q.get('page'), 500), size))
        if parts == ['files'] and method == 'POST':  # upload text, optionally converted to a Doc or Sheet
            name, text = s_(o.get('name'), 200).strip(), o.get('text')
            if not name or not isinstance(text, str) or len(text) > MAX_TEXT: return A.J(400, {'error': 'Send name and text (up to 1,000,000 characters).'})
            mime = o.get('mime') if re.fullmatch(r'[a-z]+/[a-z0-9.+-]{1,60}', str(o.get('mime') or '')) else 'text/plain'
            return A.J(201, await run(upload, name, text, s_(o.get('folder'), 200), mime, s_(o.get('convert'), 10)))
        if parts == ['folders'] and method == 'POST':
            name = s_(o.get('name'), 200).strip()
            if not name: return A.J(400, {'error': 'Send the folder name.'})
            return A.J(201, await run(create, name, 'folder', s_(o.get('parent'), 200)))
        if len(parts) == 2 and parts[0] == 'files':
            if method == 'GET': return A.J(200, await run(meta, parts[1]))
            if method == 'PATCH': return A.J(200, await run(update, parts[1], s_(o.get('name'), 200).strip(), s_(o.get('move_to'), 200)))
        if len(parts) == 3 and parts[0] == 'files' and parts[2] == 'text' and method == 'GET': return A.J(200, await run(text_of, parts[1]))
        if len(parts) == 3 and parts[0] == 'files' and parts[2] == 'trash' and method == 'POST': return A.J(200, await run(update, parts[1], '', '', True))
        if parts == ['docs'] and method == 'POST':
            title, text = s_(o.get('title'), 200).strip(), o.get('text') or ''
            if not title or not isinstance(text, str) or len(text) > MAX_TEXT: return A.J(400, {'error': 'Send the title (and optional text).'})
            d = await run(create, title, 'doc', s_(o.get('folder'), 200))
            if text: d = await run(doc_append, d['id'], text)
            return A.J(201, d)
        if len(parts) == 3 and parts[0] == 'docs' and method == 'POST':
            if parts[2] == 'append':
                text = o.get('text')
                if not isinstance(text, str) or not text or len(text) > MAX_TEXT: return A.J(400, {'error': 'Send the text to add.'})
                return A.J(200, await run(doc_append, parts[1], text))
            if parts[2] == 'replace':
                find, repl = o.get('find'), o.get('replace')
                if not isinstance(find, str) or not find or not isinstance(repl, str): return A.J(400, {'error': 'Send find and replace.'})
                return A.J(200, await run(doc_replace, parts[1], find[:5000], repl[:MAX_TEXT], o.get('match_case') is True))
        if parts == ['sheets'] and method == 'POST':
            title = s_(o.get('title'), 200).strip()
            if not title: return A.J(400, {'error': 'Send the title.'})
            d = await run(create, title, 'sheet', s_(o.get('folder'), 200))
            if o.get('rows'): await run(sheet_put, d['id'], 'A1', o['rows'])
            return A.J(201, d)
        if len(parts) == 2 and parts[0] == 'sheets' and method == 'GET': return A.J(200, await run(sheet_info, parts[1]))
        if len(parts) == 3 and parts[0] == 'sheets' and parts[2] in ('values', 'append'):
            rng = s_(q.get('range') if method == 'GET' else o.get('range'), 200) or 'A1:Z200'
            if method == 'GET' and parts[2] == 'values': return A.J(200, await run(sheet_get, parts[1], rng))
            if method in ('PUT', 'POST') and (method == 'PUT') == (parts[2] == 'values'):
                r = await run(sheet_put if method == 'PUT' else sheet_append, parts[1], rng, o.get('values'))
                try:
                    n = sum(len(x) for x in o.get('values') or [] if isinstance(x, list))
                    nm = (await run(meta, parts[1])).get('name')
                    await log(A, T, staff, chat, parts[1], nm, f'https://docs.google.com/spreadsheets/d/{parts[1]}',
                              [f"{'Write' if method == 'PUT' else 'Add rows'}: {rng} ({n} cell{'s' if n != 1 else ''})"], 'done')
                except Exception as e: print('sheet log:', type(e).__name__, flush=True)
                return A.J(200, r)
        if len(parts) == 3 and parts[0] == 'sheets' and parts[2] == 'style' and method == 'GET':  # read-only: how a range looks
            rng = s_(q.get('range'), 200).strip()
            if not rng: return A.J(400, {'error': 'Give the range, e.g. "Sheet1!A1:F40".'})
            return A.J(200, await run(sheet_style, parts[1], rng))
        if len(parts) == 3 and parts[0] == 'sheets' and parts[2] == 'batch' and method == 'POST':
            code, r = await batch_api(A, T, staff, chat, parts[1], o, tok)
            return A.J(code, r)
        return A.J(404, {'error': 'Unknown Drive request.'})
    except DriveError as e: return A.J(e.code, {'error': str(e)})


# ---------------------------------------------------------------- any change to a Sheet (Sheets batchUpdate), with guards
# The agent sends Google's batchUpdate requests. Ranges may be A1 text ("Sheet1!A5:F5") and sheetId a tab name: Palverse turns
# them into Google's grid form. Guards: protected ranges are never touched; a request that deletes, clears or overwrites data is
# risky and runs only after an owner or admin taps Approve in the chat (staff_wiring.ask_approval); every change is logged.
BATCH_MAX, BATCH_BYTES, LOG_DAYS, APPROVAL_DAYS = 100, 200_000, 90, 7
NEVER = {'addProtectedRange', 'updateProtectedRange', 'deleteProtectedRange'}
RISKY = {'findReplace', 'trimWhitespace', 'deleteDuplicates', 'mergeCells', 'pasteData', 'copyPaste', 'cutPaste', 'sortRange',
         'randomizeRange', 'textToColumns', 'autoFill', 'moveDimension'}
FORMAT_ONLY = {'PASTE_FORMAT', 'PASTE_CONDITIONAL_FORMATTING', 'PASTE_DATA_VALIDATION'}  # copyPaste / pasteData that copy only styles
DIM_REQ = {'insertDimension', 'deleteDimension', 'updateDimensionProperties', 'moveDimension', 'autoResizeDimensions',
           'addDimensionGroup', 'deleteDimensionGroup', 'updateDimensionGroup'}
LABEL = {'deleteSheet': 'Delete tab', 'deleteDimension': 'Delete rows/columns', 'deleteRange': 'Delete cells (the rest shift)',
         'findReplace': 'Find and replace', 'trimWhitespace': 'Trim spaces in cells', 'deleteDuplicates': 'Delete duplicate rows',
         'mergeCells': 'Merge cells (keeps only the top-left value)', 'pasteData': 'Paste data over cells', 'copyPaste': 'Copy over cells',
         'cutPaste': 'Move cells', 'sortRange': 'Sort', 'randomizeRange': 'Shuffle rows', 'textToColumns': 'Split text into columns',
         'autoFill': 'Auto-fill over cells', 'moveDimension': 'Move rows/columns', 'updateCells': 'Overwrite cell values',
         'repeatCell': 'Overwrite cell values', 'clearBasicFilter': 'Remove the filter', 'deleteNamedRange': 'Delete a named range',
         'deleteConditionalFormatRule': 'Delete a conditional format rule', 'deleteBanding': 'Delete alternating colors',
         'deleteFilterView': 'Delete a filter view', 'deleteEmbeddedObject': 'Delete a chart or image', 'deleteDimensionGroup': 'Ungroup rows/columns'}
CELLS_RE = re.compile(r'\$?([A-Za-z]{0,3})\$?(\d*)(?::\$?([A-Za-z]{0,3})\$?(\d*))?')
def agent_names(A): return {b['id']: ((b.get('staffList') or [{}])[0].get('name') or b.get('name') or b['id']) for b in A.BOTS}
def sheet_log(A): return A.db.drive_sheet_log
def sheet_approvals(A): return A.db.drive_sheet_approvals


def col_index(letters):
    n = 0
    for ch in letters.upper(): n = n * 26 + (ord(ch) - 64)
    return n - 1


def tab_id(tabs, name):
    """A tab's title (or its number) -> its sheetId."""
    if isinstance(name, int): return name
    name = str(name).strip()
    hit = tabs.get(name)
    if hit is None: hit = next((v for k, v in tabs.items() if k.lower() == name.lower()), None)
    if hit is None and name.isdigit() and int(name) in tabs.values(): hit = int(name)
    if hit is None: raise DriveError(400, f'No tab “{name}” in this spreadsheet (tabs: {", ".join(tabs)[:300]}). A tab added in the same call can only be named in a later call.')
    return hit


def a1(text, tabs, kind='grid'):
    """'Sheet1!A5:F5' -> GridRange; kind 'dim' -> DimensionRange ('Sheet1!5:7' rows, 'Sheet1!B:D' columns); 'coord' -> GridCoordinate."""
    s = str(text).strip()
    if '!' in s: tab, cells = s.rsplit('!', 1)
    elif s in tabs or s.lower() in (k.lower() for k in tabs) or not CELLS_RE.fullmatch(s): tab, cells = s, ''
    else: tab, cells = next(iter(tabs)), s  # cells only: the first tab
    sid = tab_id(tabs, tab.strip().strip("'").replace("''", "'"))
    m = CELLS_RE.fullmatch(cells) if cells else None
    if cells and not m: raise DriveError(400, f'Cannot read the range “{s}”: write it like "Sheet1!A5:F5", "Sheet1!5:7" or "Sheet1!B:D".')
    c1, r1, c2, r2 = (m.groups() if m else ('', '', None, None))
    if c2 is None and r2 is None: c2, r2 = c1, r1
    if kind == 'coord':
        if not (c1 and r1): raise DriveError(400, f'“{s}” must be one cell, like "Sheet1!B3".')
        return {'sheetId': sid, 'rowIndex': int(r1) - 1, 'columnIndex': col_index(c1)}
    if kind == 'dim':
        if r1 and not c1 and not c2: return {'sheetId': sid, 'dimension': 'ROWS', 'startIndex': int(r1) - 1, 'endIndex': int(r2 or r1)}
        if c1 and not r1 and not r2: return {'sheetId': sid, 'dimension': 'COLUMNS', 'startIndex': col_index(c1), 'endIndex': col_index(c2 or c1) + 1}
        raise DriveError(400, f'“{s}” must be whole rows like "Sheet1!5:7" or whole columns like "Sheet1!B:D".')
    g = {'sheetId': sid}
    if c1: g['startColumnIndex'] = col_index(c1)
    if c2: g['endColumnIndex'] = col_index(c2) + 1
    if r1: g['startRowIndex'] = int(r1) - 1
    if r2: g['endRowIndex'] = int(r2)
    if (r1 and int(r1) < 1) or (r2 and int(r2) < 1): raise DriveError(400, f'Row numbers start at 1 (“{s}”).')
    return g


def resolve(v, tabs, rtype, key=''):
    """Turn A1 text and tab names in one request into Google's forms (recursively)."""
    if isinstance(v, list): return [resolve(x, tabs, rtype, key) for x in v]
    if not isinstance(v, dict): return v
    out = {}
    for k, x in v.items():
        if isinstance(x, str) and k == 'sheetId': x = tab_id(tabs, x)
        elif isinstance(x, str) and k in ('coordinate', 'start') or (isinstance(x, str) and k == 'destination' and rtype == 'cutPaste'): x = a1(x, tabs, 'coord')
        elif isinstance(x, str) and k in ('range', 'source', 'destination', 'dimensions'): x = a1(x, tabs, 'dim' if rtype in DIM_REQ and k in ('range', 'source', 'dimensions') else 'grid')
        elif k == 'ranges' and isinstance(x, list): x = [a1(r, tabs) if isinstance(r, str) else resolve(r, tabs, rtype, k) for r in x]
        else: x = resolve(x, tabs, rtype, k)
        out[k] = x
    return out


def texts(v):
    """The A1 ranges and tab names written in a request, for the approval message."""
    if isinstance(v, dict): return [y for k, x in v.items() for y in ([x] if isinstance(x, str) and k in ('range', 'source', 'destination', 'sheetId', 'dimensions', 'start', 'coordinate') else texts(x))]
    if isinstance(v, list): return [y for x in v for y in texts(x)]
    return []


def kind_of(rq):
    """-> (type, 'never' | 'risky' | 'ok') of one batchUpdate request."""
    if not isinstance(rq, dict) or len(rq) != 1 or not isinstance(next(iter(rq.values())), dict):
        raise DriveError(400, 'Each request is one object with one key, e.g. {"repeatCell": {...}} (Google Sheets batchUpdate format).')
    t, body = next(iter(rq.items()))
    if t in NEVER: return t, 'never'
    if t in ('copyPaste', 'pasteData') and str(body.get('pasteType' if t == 'copyPaste' else 'type') or '') in FORMAT_ONLY: return t, 'ok'  # styles only, no data
    if t.startswith(('delete', 'clear')) or t in RISKY: return t, 'risky'
    if t in ('updateCells', 'repeatCell'):
        f = str(body.get('fields') or '')
        if f.strip() == '*' or 'userEnteredValue' in f or 'formattedValue' in f: return t, 'risky'
    return t, 'ok'


def label(t, rq):
    where = ', '.join(dict.fromkeys(str(x) for x in texts(rq)))[:200]
    return (LABEL.get(t) or re.sub(r'(?<!^)([A-Z])', r' \1', t).capitalize()) + (f': {where}' if where else '')


# ---------------------------------------------------------------- reading a Sheet's styles (read-only), summarized for the agent
STYLE_FIELDS = ('sheets(properties(sheetId,title,gridProperties(frozenRowCount,frozenColumnCount)),merges,conditionalFormats,'
                'data(startRow,startColumn,rowMetadata(pixelSize,hiddenByUser,hiddenByFilter),columnMetadata(pixelSize,hiddenByUser),'
                'rowData(values(effectiveFormat(backgroundColor,textFormat(bold,italic,underline,strikethrough,fontSize,fontFamily,foregroundColor),'
                'horizontalAlignment,verticalAlignment,wrapStrategy,numberFormat,borders)))))')
STYLE_LINES = 400


def col_letter(n):  # 0 -> A
    s, n = '', n + 1
    while n: n, r = divmod(n - 1, 26); s = chr(65 + r) + s
    return s


def hexc(c):
    c = c or {}
    return '#%02X%02X%02X' % tuple(round(max(0, min(1, float(c.get(k) or 0))) * 255) for k in ('red', 'green', 'blue'))


def cell_style(f):
    """effectiveFormat -> a short text ('bold · bg #F4CCCC · right · "#,##0"'); '' for a plain cell."""
    if not f: return ''
    out, t = [], f.get('textFormat') or {}
    if 'backgroundColor' in f and hexc(f['backgroundColor']) != '#FFFFFF': out.append('bg ' + hexc(f['backgroundColor']))
    if 'foregroundColor' in t and hexc(t['foregroundColor']) != '#000000': out.append('text ' + hexc(t['foregroundColor']))
    out += [k for k in ('bold', 'italic', 'underline', 'strikethrough') if t.get(k)]
    if t.get('fontSize') and t['fontSize'] != 10: out.append(f"size {t['fontSize']}")
    if t.get('fontFamily') and t['fontFamily'] != 'Arial': out.append(t['fontFamily'])
    if f.get('horizontalAlignment') in ('CENTER', 'RIGHT'): out.append(f['horizontalAlignment'].lower())
    if f.get('verticalAlignment') in ('MIDDLE', 'TOP'): out.append('v-' + f['verticalAlignment'].lower())
    if f.get('wrapStrategy') == 'WRAP': out.append('wrap')
    nf = f.get('numberFormat') or {}
    if nf.get('pattern') or nf.get('type') not in (None, 'TEXT', 'NUMBER_FORMAT_TYPE_UNSPECIFIED'):
        out.append('number ' + (f'"{nf["pattern"]}"' if nf.get('pattern') else nf.get('type', '').lower()))
    b = f.get('borders') or {}
    sides = [f"{s}{'' if (b[s].get('style') or 'SOLID') == 'SOLID' else ' ' + b[s]['style'].lower()}{'' if hexc(b[s].get('color')) == '#000000' else ' ' + hexc(b[s].get('color'))}"
             for s in ('top', 'bottom', 'left', 'right') if (b.get(s) or {}).get('style') not in (None, 'NONE')]
    if sides: out.append('border ' + ', '.join(sides))
    return ' · '.join(out)


def a1_of(g, title):
    r0, r1, c0, c1 = g.get('startRowIndex'), g.get('endRowIndex'), g.get('startColumnIndex'), g.get('endColumnIndex')
    a = (col_letter(c0) if c0 is not None else 'A') + (str(r0 + 1) if r0 is not None else '')
    b = (col_letter(c1 - 1) if c1 is not None else '') + (str(r1) if r1 is not None else '')
    return f"{title}!{a}:{b}" if (a != b) else f"{title}!{a}"


def overlaps(g, r0, r1, c0, c1):
    return (g.get('startRowIndex', 0) < r1 and g.get('endRowIndex', 10**7) > r0 and g.get('startColumnIndex', 0) < c1 and g.get('endColumnIndex', 10**5) > c0)


def rule_text(cf, title):
    where = ', '.join(a1_of(g, title) for g in cf.get('ranges') or [])
    if cf.get('gradientRule'): return f'{where}: color scale'
    br = cf.get('booleanRule') or {}; cond = br.get('condition') or {}
    vals = ', '.join(str(v.get('userEnteredValue', v.get('relativeDate', ''))) for v in cond.get('values') or [])
    return f"{where}: when {(cond.get('type') or '?').lower().replace('_', ' ')}{(' ' + vals) if vals else ''} -> {cell_style(br.get('format') or {}) or 'format'}"


def sheet_style(tok, fid, rng):
    """The styles of a range, grouped: cells that look the same share one line ('AV3:AY360  right · number "#,##0"')."""
    r = g('GET', f'{SHEETS}/{fid}?ranges={urllib.parse.quote(rng, safe="")}&includeGridData=true&fields={urllib.parse.quote(STYLE_FIELDS, safe="(),")}', tok, limit=30_000_000)
    sh = (r.get('sheets') or [{}])[0]; p = sh.get('properties') or {}; title = p.get('title') or ''
    data = (sh.get('data') or [{}])[0]; R0, C0 = data.get('startRow', 0), data.get('startColumn', 0)
    rows = data.get('rowData') or []
    if sum(len(x.get('values') or []) for x in rows) > MAX_CELLS: raise DriveError(400, f'That range has more than {MAX_CELLS} cells; read a smaller block.')
    width = max([len(x.get('values') or []) for x in rows] + [len(data.get('columnMetadata') or [])])
    segs = []  # per row: [(c_from, c_to, style)]
    for x in rows:
        st = [cell_style(v.get('effectiveFormat')) for v in x.get('values') or []]
        row, j = [], 0
        while j < len(st):
            k = j
            while k + 1 < len(st) and st[k + 1] == st[j]: k += 1
            if st[j]: row.append((j, k, st[j]))
            j = k + 1
        segs.append(tuple(row))
    lines, i = [], 0
    while i < len(segs):  # rows with the same pattern become one block
        k = i
        while k + 1 < len(segs) and segs[k + 1] == segs[i]: k += 1
        for c0, c1, s in segs[i]:
            a, b = f'{col_letter(C0 + c0)}{R0 + i + 1}', f'{col_letter(C0 + c1)}{R0 + k + 1}'
            lines.append(f"{a if a == b else a + ':' + b}  {s}")
        i = k + 1
    r1, c1 = R0 + max(len(rows), len(data.get('rowMetadata') or [])), C0 + width
    merges = [a1_of(m, title) for m in sh.get('merges') or [] if overlaps(m, R0, r1, C0, c1)]
    rules = [rule_text(cf, title) for cf in sh.get('conditionalFormats') or [] if any(overlaps(gr, R0, r1, C0, c1) for gr in cf.get('ranges') or [])]
    cm = data.get('columnMetadata') or []
    widths = ' '.join(f"{col_letter(C0 + j)}:{m.get('pixelSize')}" for j, m in enumerate(cm) if m.get('pixelSize'))
    hidden_c = [col_letter(C0 + j) for j, m in enumerate(cm) if m.get('hiddenByUser')]
    hidden_r = [str(R0 + j + 1) for j, m in enumerate(data.get('rowMetadata') or []) if m.get('hiddenByUser') or m.get('hiddenByFilter')]
    gp = p.get('gridProperties') or {}
    return {'tab': title, 'range': rng, 'styles': lines[:STYLE_LINES], 'truncated': len(lines) > STYLE_LINES, 'merged': merges[:200], 'rules': rules[:50],
            'column_widths_px': widths, 'hidden_columns': hidden_c, 'hidden_rows': hidden_r[:200],
            'frozen': {'rows': gp.get('frozenRowCount', 0), 'columns': gp.get('frozenColumnCount', 0)}}


def sheet_batch(tok, fid, requests):
    r = g('POST', f'{SHEETS}/{fid}:batchUpdate', tok, {'requests': requests})
    return [x for x in (r.get('replies') or [])]


def trim(v, n=20_000):
    s = json.dumps(v, ensure_ascii=False)
    return v if len(s) <= n else {'note': f'Google answered with {len(s)} characters; cut.', 'start': s[:n]}


async def log(A, T, staff, chat, fid, name, url, what, status, **extra):
    d = {'id': 'sl_' + secrets.token_hex(6), 'tenant_id': T, 'staff': staff, 'by': (chat or {}).get('by'), 'file': fid, 'name': name, 'url': url,
         'what': what, 'status': status, 'ts': now_ms(), 'expire_at': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=LOG_DAYS), **extra}
    await sheet_log(A).insert_one(dict(d)); return d['id']


async def batch_api(A, T, staff, chat, fid, o, tok):
    """POST /api/drive/sheets/<id>/batch {requests: [...], summary}: safe changes run now; risky ones wait for Approve in the chat."""
    rqs = o.get('requests')
    if not isinstance(rqs, list) or not rqs: return 400, {'error': 'Send requests: a list of Google Sheets batchUpdate requests.'}
    if len(rqs) > BATCH_MAX: return 400, {'error': f'At most {BATCH_MAX} requests in one call.'}
    if len(json.dumps(rqs)) > BATCH_BYTES: return 400, {'error': 'The requests are too large; split them into several calls.'}
    kinds = [kind_of(r) for r in rqs]
    if any(k == 'never' for _, k in kinds):
        return 403, {'error': 'Protected ranges are managed by people in Google Sheets; the agent cannot add, change or remove them.'}
    info = await asyncio.to_thread(sheet_info, tok, fid)
    tabs = {t['title']: t['sheetId'] for t in info['tabs']}
    done = [resolve(r, tabs, t) for r, (t, _) in zip(rqs, kinds)]
    what = [label(t, r) for r, (t, _) in zip(rqs, kinds)]
    risky = [w for w, (_, k) in zip(what, kinds) if k == 'risky']
    if not risky:
        try: replies = await asyncio.to_thread(sheet_batch, tok, fid, done)
        except DriveError as e:
            await log(A, T, staff, chat, fid, info['title'], info['url'], what, 'failed', error=str(e)[:300]); raise
        await log(A, T, staff, chat, fid, info['title'], info['url'], what, 'done')
        return 200, {'done': True, 'changes': what, 'url': info['url'], 'replies': trim(replies)}
    summary = re.sub(r'\s+', ' ', str(o.get('summary') or '')).strip()[:500]
    if len(summary) < 8: return 400, {'error': 'This change deletes, clears or overwrites data, so a person approves it first. Add --summary with what will change, '
                                               'in plain words (e.g. "Delete rows 5-7 (the cancelled orders) in Sheet1").', 'risky': risky}
    if not (chat or {}).get('wid'): return 409, {'error': 'This change deletes, clears or overwrites data and needs an owner or admin to approve it in a chat, '
                                                          'but this conversation has none. Ask the person to make it in Google Sheets.', 'risky': risky}
    import staff_wiring as SW
    aid = 'sa_' + secrets.token_hex(8)
    await sheet_approvals(A).insert_one({'id': aid, 'tenant_id': T, 'staff': staff, 'file': fid, 'name': info['title'], 'url': info['url'], 'requests': done,
                                         'what': what, 'risky': risky, 'summary': summary, 'chat': chat, 'status': 'pending', 'created': now_ms(),
                                         'expire_at': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=APPROVAL_DAYS)})
    others = len(what) - len(risky)
    text = (f"📊 {agent_names(A).get(staff, 'The agent')} wants to change a Google Sheet\nFile: {info['title']}\n{info['url']}\n\n{summary}\n\n"
            "Deletes, clears or overwrites:\n" + '\n'.join('• ' + x for x in risky[:15]) + (f'\n• … and {len(risky) - 15} more' if len(risky) > 15 else '')
            + (f"\n\nAlso {others} other change{'s' if others != 1 else ''} (formatting, rows, tabs…) in the same step." if others else '')
            + '\n\nIf it goes wrong: Google Sheets → File → Version history.')
    try: ok = await SW.ask_approval(A, chat['wid'], chat['chat_id'], text, aid, 'sheet')
    except Exception as e: print('sheet ask:', type(e).__name__, e, flush=True); ok = False
    if not ok:
        await sheet_approvals(A).delete_one({'id': aid})
        return 409, {'error': 'Could not post the approval request in this chat (approval buttons need a Telegram chat). Ask the person to make this change in Google Sheets.', 'risky': risky}
    await log(A, T, staff, chat, fid, info['title'], info['url'], what, 'waiting', approval=aid, summary=summary)
    return 202, {'pending': True, 'approval_id': aid, 'risky': risky,
                 'message': 'Not changed yet: the request is posted in this chat with Approve and Reject buttons. An owner or admin must tap Approve.'}


async def sheet_approval_tap(A, T, staff, aid, ok, who):
    """An owner or admin tapped Approve / Reject (staff_wiring.tap checks who) -> the line added to the message."""
    d = await sheet_approvals(A).find_one_and_update({'id': aid, 'tenant_id': T, 'staff': staff, 'status': 'pending'},
                                                     {'$set': {'status': 'running' if ok else 'rejected', 'by': who, 'at': now_ms()}})
    if not d: return 'This request was already handled or has expired.'
    if not ok:
        await sheet_log(A).update_one({'approval': aid}, {'$set': {'status': 'rejected', 'approver': who}})
        return f'✖️ Rejected by {who}. The sheet was not changed.'
    try:
        tok = await token(A, T)
        await asyncio.to_thread(sheet_batch, tok, d['file'], d['requests'])
        st, line = 'done', f'✅ Approved by {who} and applied.'
    except DriveError as e: st, line = 'failed', f'⚠️ Approved by {who}, but Google refused it: {str(e)[:300]}'
    await sheet_approvals(A).update_one({'id': aid}, {'$set': {'status': st}})
    await sheet_log(A).update_one({'approval': aid}, {'$set': {'status': st, 'approver': who, 'applied': now_ms()}})
    return line


async def owner_log(A, T):
    """the ☰ menu → Connectors → Google Drive → Sheet changes: the workspace's last changes (kept 90 days)."""
    names = agent_names(A)
    return [{**{k: d.get(k) for k in ('id', 'by', 'file', 'name', 'url', 'what', 'status', 'ts', 'summary', 'approver', 'error')}, 'agent': names.get(d['staff'], d['staff'])}
            async for d in sheet_log(A).find({'tenant_id': T}, {'_id': 0}).sort('ts', -1).limit(100)]


async def ensure_indexes(A):
    await states(A).create_index('state', unique=True)
    await states(A).create_index('expire_at', expireAfterSeconds=0)
    await sheet_log(A).create_index([('tenant_id', 1), ('ts', -1)])
    await sheet_log(A).create_index('approval', sparse=True)
    await sheet_log(A).create_index('expire_at', expireAfterSeconds=0)
    await sheet_approvals(A).create_index('id', unique=True)
    await sheet_approvals(A).create_index('expire_at', expireAfterSeconds=0)
