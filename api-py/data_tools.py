"""Airtable and Supabase for a workspace's agents (docs/data-tools.md).

One account of each per workspace, connected by an owner or admin under the ☰ menu → Connectors:
  Airtable  a Personal Access Token          tool_accounts {tenant_id, tool: 'airtable', key_enc, hint, account}
  Supabase  the project URL and an API key   tool_accounts {tenant_id, tool: 'supabase', url, key_enc, hint, kind}
Palverse keeps the keys (encrypted) and calls the service for the agent. The agent's skill reaches /api/airtable or /api/supabase
only with a per-turn skill token (scopes 'airtable' / 'supabase'), never with the key itself."""
import asyncio, base64, json, re, time, urllib.error, urllib.parse, urllib.request

AT = 'https://api.airtable.com/v0'
BASE_RE, REC_RE = re.compile(r'^app[A-Za-z0-9]{14}$'), re.compile(r'^rec[A-Za-z0-9]{14}$')
TABLE_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,62}$')                            # Supabase (Postgres) table / function names
SB_URL_RE = re.compile(r'^https://[a-z0-9-]{3,63}(\.[a-z0-9-]{1,63})+$')
QUERY_RE = re.compile(r'^[A-Za-z0-9_.,:()*!=&%+\-" ]{0,2000}$')                   # a PostgREST query string (filters, order, select)
MAX_ROWS = 1000


class DataError(Exception):
    def __init__(self, code, message): super().__init__(message); self.code = code


def now_ms(): return int(time.time() * 1000)
def acc(A): return A.db.tool_accounts
def hint(v): return '…' + v[-4:]


def http(method, url, headers, body=None, who='The service'):
    """-> (status, parsed JSON or None). Raises DataError with a reason the person can act on."""
    data = json.dumps(body).encode() if body is not None else None
    h = {'User-Agent': 'Palverse-Data/1', **headers, **({'Content-Type': 'application/json'} if data is not None else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=h), timeout=40) as r:
            raw = r.read(5_000_001)
            if len(raw) > 5_000_000: raise DataError(413, f'{who} sent more than 5 MB: ask for fewer rows or fields.')
            return r.status, (json.loads(raw) if raw.strip() else None)
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read(50_000) or b'{}')
        except ValueError: d = {}
        err = d.get('error') if isinstance(d, dict) else None
        msg = (err.get('message') if isinstance(err, dict) else err) or (d.get('message') or d.get('hint') or d.get('details') if isinstance(d, dict) else '') or ''
        if e.code in (401, 403) and not msg: msg = 'the key was not accepted, or it has no access to this'
        raise DataError(e.code if e.code in (400, 401, 403, 404, 409, 422, 429) else 502, f'{who} answered {e.code}: {str(msg)[:400]}') from None
    except (urllib.error.URLError, OSError) as e: raise DataError(502, f'{who} could not be reached ({type(e).__name__}).') from None


# ---------------------------------------------------------------- Airtable
def at_h(key): return {'Authorization': 'Bearer ' + key}
def at(method, path, key, body=None): return http(method, AT + path, at_h(key), body, 'Airtable')[1] or {}


def at_check(key):
    """The token works: whoami (needs no scope). -> account label."""
    d = at('GET', '/meta/whoami', key)
    return d.get('email') or d.get('id') or 'Airtable account'


def chunks(xs, n): return [xs[i:i + n] for i in range(0, len(xs), n)]


def records_in(v, need_id=False):
    if not isinstance(v, list) or not v or len(v) > 100: raise DataError(400, 'Send 1 to 100 records.')
    out = []
    for r in v:
        if not isinstance(r, dict) or not isinstance(r.get('fields'), dict) or (need_id and not REC_RE.match(str(r.get('id') or ''))):
            raise DataError(400, 'Each record is {"fields": {...}}' + (' with its "id" (rec…)' if need_id else '') + '.')
        out.append({'fields': r['fields'], **({'id': r['id']} if need_id else {})})
    return out


TYPE_RE = re.compile(r'^[a-zA-Z]{3,40}$')
FIELD_DEFAULTS = {  # field types Airtable refuses without options: sensible defaults when the agent sends none
    'number': {'precision': 0}, 'percent': {'precision': 0}, 'currency': {'precision': 2, 'symbol': '$'},
    'date': {'dateFormat': {'name': 'iso'}},
    'dateTime': {'dateFormat': {'name': 'iso'}, 'timeFormat': {'name': '24hour'}, 'timeZone': 'utc'},
    'checkbox': {'icon': 'check', 'color': 'greenBright'}, 'rating': {'max': 5, 'icon': 'star', 'color': 'yellowBright'},
    'singleSelect': {'choices': []}, 'multipleSelects': {'choices': []}}


def fields_in(v, most=50):
    """[{name, type, options?, description?}] -> what Airtable's schema API takes (options filled in where required)."""
    if not isinstance(v, list) or not v or len(v) > most: raise DataError(400, f'Send fields: a list of 1 to {most} {{"name", "type"}}.')
    out = []
    for f in v:
        if not isinstance(f, dict) or not isinstance(f.get('name'), str) or not 1 <= len(f['name'].strip()) <= 255 or not TYPE_RE.match(str(f.get('type') or '')):
            raise DataError(400, 'Each field is {"name": "...", "type": "singleLineText"} (optional "options", "description").')
        x = {'name': f['name'].strip(), 'type': f['type']}
        opts = f.get('options') if isinstance(f.get('options'), dict) else FIELD_DEFAULTS.get(f['type'])
        if opts is not None: x['options'] = opts
        if isinstance(f.get('description'), str) and f['description'].strip(): x['description'] = f['description'][:20000]
        out.append(x)
    return out


async def airtable_schema(run, base, parts, method, o, key):
    """/bases/<base>/schema/tables (POST: a new table) and /bases/<base>/schema/fields (POST: add fields; PATCH: rename one).
    Airtable's API cannot change a field's type or delete fields or tables: that stays in the Airtable app."""
    if parts == ['tables'] and method == 'POST':
        name = str(o.get('name') or '').strip()
        if not 1 <= len(name) <= 255: raise DataError(400, 'Send the new table\'s name.')
        body = {'name': name, 'fields': fields_in(o.get('fields'))}
        if isinstance(o.get('description'), str) and o['description'].strip(): body['description'] = o['description'][:20000]
        t = await run('POST', f'/meta/bases/{base}/tables', key, body)
        return 201, {'table': {'id': t.get('id'), 'name': t.get('name'), 'fields': [{k: f.get(k) for k in ('id', 'name', 'type')} for f in t.get('fields') or []]}}
    if parts != ['fields'] or method not in ('POST', 'PATCH'): raise DataError(404, 'Unknown Airtable request.')
    want = str(o.get('table') or '').strip()
    tables = (await run('GET', f'/meta/bases/{base}/tables', key)).get('tables') or []
    t = next((t for t in tables if want in (t.get('id'), t.get('name'))), None)
    if not t: raise DataError(404, f'No table "{want[:200]}" in this base. Run `tables` for the names.')
    have = {f.get('name'): f for f in t.get('fields') or []}
    if method == 'POST':
        added, skipped = [], []
        for f in fields_in(o.get('fields')):
            if f['name'] in have: skipped.append(f['name']); continue
            r = await run('POST', f"/meta/bases/{base}/tables/{t['id']}/fields", key, f)
            added.append({k: r.get(k) for k in ('id', 'name', 'type')})
        return 201, {'table': t['id'], 'added': added, 'already_there': skipped}
    f = have.get(str(o.get('field') or '')) or next((x for x in have.values() if x.get('id') == o.get('field')), None)
    if not f: raise DataError(404, f'No field "{str(o.get("field"))[:200]}" in {t.get("name")}.')
    body = {k: o[k].strip() for k in ('name', 'description') if isinstance(o.get(k), str) and o[k].strip()}
    if not body: raise DataError(400, 'Send a new "name" and/or "description" for the field.')
    r = await run('PATCH', f"/meta/bases/{base}/tables/{t['id']}/fields/{f['id']}", key, body)
    return 200, {'field': {k: r.get(k) for k in ('id', 'name', 'type', 'description')}}


async def airtable_api(A, parts, method, q, o, key):
    run = lambda *a: asyncio.to_thread(at, *a)
    if parts == ['bases'] and method == 'GET':
        d = await run('GET', '/meta/bases' + (f"?offset={urllib.parse.quote(q['offset'])}" if q.get('offset') else ''), key)
        return 200, {'bases': [{k: b.get(k) for k in ('id', 'name', 'permissionLevel')} for b in d.get('bases') or []], 'offset': d.get('offset')}
    if not parts[1:] or not BASE_RE.match(parts[1]): raise DataError(400, 'Use a base id (app…) from `bases`.')
    base = parts[1]
    if len(parts) == 2 and method == 'GET':
        d = await run('GET', f'/meta/bases/{base}/tables', key)
        return 200, {'tables': [{'id': t.get('id'), 'name': t.get('name'), 'primaryFieldId': t.get('primaryFieldId'),
                                 'fields': [{k: f.get(k) for k in ('id', 'name', 'type')} for f in t.get('fields') or []],
                                 'views': [v.get('name') for v in t.get('views') or []]} for t in d.get('tables') or []]}
    if len(parts) == 4 and parts[2] == 'schema': return await airtable_schema(run, base, parts[3:], method, o or {}, key)
    if len(parts) != 3 or not 1 <= len(parts[2]) <= 200: raise DataError(404, 'Unknown Airtable request.')
    tpath = f'/{base}/{urllib.parse.quote(parts[2], safe="")}'
    if method == 'GET':
        params = [('pageSize', str(min(100, max(1, int(q.get('max') or 100) if str(q.get('max') or '').isdigit() else 100))))]
        if q.get('formula'): params.append(('filterByFormula', q['formula'][:2000]))
        if q.get('view'): params.append(('view', q['view'][:200]))
        if q.get('offset'): params.append(('offset', q['offset'][:500]))
        for f in [x for x in str(q.get('fields') or '').split(',') if x.strip()][:50]: params.append(('fields[]', f.strip()))
        if q.get('sort'): params += [('sort[0][field]', q['sort'].lstrip('-')[:200]), ('sort[0][direction]', 'desc' if q['sort'].startswith('-') else 'asc')]
        d = await run('GET', tpath + '?' + urllib.parse.urlencode(params), key)
        return 200, {'records': d.get('records') or [], 'offset': d.get('offset')}
    if method in ('POST', 'PATCH'):
        recs, out = records_in(o.get('records'), method == 'PATCH'), []
        for part in chunks(recs, 10):  # Airtable takes 10 records per request
            out += (await run(method, tpath, key, {'records': part, 'typecast': True})).get('records') or []
        return (201 if method == 'POST' else 200), {'records': out}
    if method == 'DELETE':
        ids = [x for x in str(q.get('ids') or '').split(',') if x]
        if not ids or len(ids) > 50 or not all(REC_RE.match(x) for x in ids): raise DataError(400, 'Send ids=rec…,rec… (1 to 50).')
        out = []
        for part in chunks(ids, 10):
            out += (await run('DELETE', tpath + '?' + urllib.parse.urlencode([('records[]', x) for x in part]), key)).get('records') or []
        return 200, {'deleted': [r.get('id') for r in out if r.get('deleted')]}
    raise DataError(405, 'Not allowed.')


# ---------------------------------------------------------------- Supabase (PostgREST)
def key_kind(key):
    """'secret' (bypasses Row Level Security: service_role JWT or sb_secret_) or 'public' (anon JWT or sb_publishable_: RLS applies)."""
    if key.startswith('sb_secret_'): return 'secret'
    if key.startswith('sb_publishable_'): return 'public'
    try:
        part = key.split('.')[1]
        role = json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4))).get('role')
    except (IndexError, ValueError, AttributeError): role = None
    return 'secret' if role == 'service_role' else 'public'


def sb_h(key, extra=None):
    return {'apikey': key, **({'Authorization': 'Bearer ' + key} if key.startswith('eyJ') else {}), **(extra or {})}


def sb(method, url, key, path, body=None, extra=None):
    return http(method, url.rstrip('/') + '/rest/v1' + path, sb_h(key, extra), body, 'Supabase')


def sb_check(url, key):
    """The key works on this project: the REST root answers (it lists the exposed tables)."""
    return sb('GET', url, key, '/', extra={'Accept': 'application/openapi+json'})[1] or {}


def sb_tables(spec):
    defs = (spec or {}).get('definitions') or {}
    return [{'table': name, 'columns': [{'name': c, 'type': (v or {}).get('format') or (v or {}).get('type')} for c, v in ((d or {}).get('properties') or {}).items()]}
            for name, d in sorted(defs.items())]


def sb_query(q, need_filter=False):
    s = str(q.get('query') or '').strip().lstrip('?')
    if not QUERY_RE.match(s): raise DataError(400, 'The query has characters PostgREST filters do not use.')
    pairs = urllib.parse.parse_qsl(s, keep_blank_values=True)
    filters = [k for k, v in pairs if k not in ('select', 'order', 'limit', 'offset') and '.' in v]
    if need_filter and not filters: raise DataError(400, 'Updating or deleting needs a filter, e.g. query="id=eq.42" (never the whole table).')
    lim = next((v for k, v in pairs if k == 'limit'), None)
    if not need_filter:
        pairs = [(k, v) for k, v in pairs if k != 'limit'] + [('limit', str(min(MAX_ROWS, int(lim) if str(lim or '').isdigit() else 100)))]
    return urllib.parse.urlencode(pairs, safe='.,:()*!"')


async def supabase_api(A, parts, method, q, o, url, key):
    run = lambda *a, **k: asyncio.to_thread(sb, *a, **k)
    ret = {'Prefer': 'return=representation'}
    if parts == ['tables'] and method == 'GET':
        return 200, {'tables': sb_tables((await run('GET', url, key, '/', extra={'Accept': 'application/openapi+json'}))[1])}
    if len(parts) == 2 and parts[0] == 'rpc' and method == 'POST':  # /rpc/<function>
        if not TABLE_RE.match(parts[1]): raise DataError(400, 'That is not a function name.')
        args = o.get('args') if isinstance(o.get('args'), dict) else {}
        return 200, {'result': (await run('POST', url, key, f'/rpc/{parts[1]}', args))[1]}
    if len(parts) != 2 or parts[0] != 'tables' or not TABLE_RE.match(parts[1]): raise DataError(404, 'Unknown Supabase request.')  # /tables/<table>
    t = '/' + parts[1]
    if method == 'GET': return 200, {'rows': (await run('GET', url, key, f'{t}?{sb_query(q)}'))[1] or []}
    if method == 'POST':
        rows = o.get('rows')
        if not isinstance(rows, list) or not rows or len(rows) > MAX_ROWS or not all(isinstance(r, dict) for r in rows): raise DataError(400, f'Send rows: a list of 1 to {MAX_ROWS} objects.')
        return 201, {'rows': (await run('POST', url, key, t, rows, ret))[1] or []}
    if method == 'PATCH':
        if not isinstance(o.get('values'), dict) or not o['values']: raise DataError(400, 'Send values: the columns to change.')
        return 200, {'rows': (await run('PATCH', url, key, f'{t}?{sb_query(q, True)}', o['values'], ret))[1] or []}
    if method == 'DELETE': return 200, {'rows': (await run('DELETE', url, key, f'{t}?{sb_query(q, True)}', None, ret))[1] or []}
    raise DataError(405, 'Not allowed.')


# ---------------------------------------------------------------- connections (tool_accounts) and the agent routes
async def connect(A, T, tool, body, email):
    key = str(body.get('key') or '').strip()
    if tool == 'airtable':
        if not re.fullmatch(r'pat[A-Za-z0-9]{10,30}\.[A-Za-z0-9]{20,100}', key): raise DataError(400, 'Paste an Airtable personal access token (it starts with "pat").')
        account = await asyncio.to_thread(at_check, key)
        await acc(A).update_one({'tenant_id': T, 'tool': 'airtable'}, {'$set': {'key_enc': A.enc_key(key), 'hint': hint(key), 'account': account, 'updated': now_ms(), 'by': email}}, upsert=True)
        return f'Airtable connected ({account}).'
    if tool == 'supabase':
        url = str(body.get('url') or '').strip().rstrip('/')
        if not SB_URL_RE.match(url): raise DataError(400, 'Paste the project URL, e.g. https://abcdefghijklm.supabase.co')
        if not re.fullmatch(r'(eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|sb_(secret|publishable)_[A-Za-z0-9_-]{10,200})', key):
            raise DataError(400, 'Paste a Supabase API key (sb_secret_…, sb_publishable_…, or a service_role / anon key).')
        spec = await asyncio.to_thread(sb_check, url, key)
        kind = key_kind(key)
        await acc(A).update_one({'tenant_id': T, 'tool': 'supabase'}, {'$set': {'url': url, 'key_enc': A.enc_key(key), 'hint': hint(key), 'kind': kind,
                                                                                'tables': len((spec or {}).get('definitions') or {}), 'updated': now_ms(), 'by': email}}, upsert=True)
        return f'Supabase connected ({len((spec or {}).get("definitions") or {})} tables visible' + (', full access: the key bypasses Row Level Security' if kind == 'secret' else ', Row Level Security applies') + ').'
    raise DataError(404, 'Unknown tool.')


async def status(A, T):
    out = {}
    d = await acc(A).find_one({'tenant_id': T, 'tool': 'airtable'})
    out['airtable'] = {'state': 'connected', 'detail': f"{d.get('account')} · token {d.get('hint')}"} if d else {'state': 'not_connected', 'detail': 'An Airtable personal access token'}
    d = await acc(A).find_one({'tenant_id': T, 'tool': 'supabase'})
    out['supabase'] = ({'state': 'connected', 'detail': f"{d.get('url', '').removeprefix('https://')} · {'secret key: full access' if d.get('kind') == 'secret' else 'public key: Row Level Security applies'}"}
                       if d else {'state': 'not_connected', 'detail': 'A Supabase project URL and API key'})
    return out


async def agent_api(A, req, p, method, T, tool):
    """/api/airtable/... and /api/supabase/... for an agent's skill (skill token of that scope)."""
    parts = [urllib.parse.unquote(x) for x in p.split('/')[3:] if x]
    o = (await A.jbody(req, 2_000_000) or {}) if method in ('POST', 'PATCH') else {}
    if not isinstance(o, dict): return A.J(400, {'error': 'Send a JSON object.'})
    q = {k: str(v) for k, v in dict(req.query_params).items()}
    d = await acc(A).find_one({'tenant_id': T, 'tool': tool})
    label = 'Airtable' if tool == 'airtable' else 'Supabase'
    if not d: return A.J(409, {'error': f'{label} is not connected. An owner or admin connects it in the ☰ menu → Connectors → {label}.'})
    key = A.dec_key(d['key_enc'])
    try:
        if not parts and method == 'GET':
            return A.J(200, {'account': d.get('account')} if tool == 'airtable' else {'project': d.get('url'), 'key': 'secret (full access)' if d.get('kind') == 'secret' else 'public (RLS applies)'})
        code, body = await (airtable_api(A, parts, method, q, o, key) if tool == 'airtable' else supabase_api(A, parts, method, q, o, d['url'], key))
        return A.J(code, body)
    except DataError as e:
        if e.code == 401: return A.J(409, {'error': f'{label} did not accept the saved key any more. An owner or admin reconnects it in the ☰ menu → Connectors → {label}.'})
        return A.J(e.code, {'error': str(e)})
