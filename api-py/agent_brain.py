"""The second-brain skill: a workspace's knowledge kept as Markdown notes (docs/agent-brain.md). Set 2026-12-24.

Two kinds of brain, each a flat collection of .md files with folder-style paths (clients/acme.md):
  personal  one per agent; only that agent reads or writes it
  company   one per workspace; every agent with the skill reads and writes it (when the person asks it to)
An agent's default brain (`use`, stored per agent) is the one a command reaches when it names none; it starts as personal.
The skill is a normal tool: switched on or off per agent (Agent Settings, or manage.py tools --add/--remove second-brain).

/api/agent/brain (skill token, scope brain):
  GET    /api/agent/brain?brain=B                     the files (path, size, updated, by), the default brain, usage
  GET    /api/agent/brain/file?brain=B&path=P         one file with its text
  PUT    /api/agent/brain/file {brain, path, text, mode: write|append|create}
  DELETE /api/agent/brain/file?brain=B&path=P
  POST   /api/agent/brain/move {brain, from, to}
  GET    /api/agent/brain/search?brain=B|all&q=Q      files whose path or text holds Q, with matching lines
  GET|PUT /api/agent/brain/settings {default: personal|company}
B is personal, company, or left out for the agent's default."""
import re, time

FILE_MAX, BRAIN_FILES, BRAIN_BYTES = 100 * 1024, 500, 10 * 1024 * 1024
PATH_MAX, DEPTH_MAX, SEARCH_MAX, SNIPPETS, SNIPPET_LEN = 120, 4, 30, 3, 200
KINDS = ('personal', 'company')
SEG_RE = re.compile(r'^\w[\w .()-]{0,59}$')  # one folder or file name: letters (any script), digits, space . _ - ( )


class BrainError(ValueError):
    def __init__(s, msg, code=400): super().__init__(msg); s.code = code


def coll(A): return A.db.second_brain
def prefs(A): return A.db.second_brain_prefs
async def ensure_indexes(A):
    await coll(A).create_index([('tenant_id', 1), ('brain', 1), ('path', 1)], unique=True)
    await prefs(A).create_index([('tenant_id', 1), ('staff', 1)], unique=True)


def now_ms(): return int(time.time() * 1000)


def norm_path(v):
    """'Clients / Acme' -> 'Clients/Acme.md'. Folders by '/', at most 3 deep; every name plain; always ends in .md."""
    p = re.sub(r'\s*/\s*', '/', str(v or '').strip().replace('\\', '/')).strip('/')
    if not p: raise BrainError('path is required, e.g. clients/acme.md')
    if not p.lower().endswith('.md'): p += '.md'
    parts = p.split('/')
    if len(parts) > DEPTH_MAX: raise BrainError(f'a path has at most {DEPTH_MAX - 1} folders')
    for s in parts:
        if s.startswith('.') or not SEG_RE.match(s): raise BrainError(f'"{s}" is not a plain file or folder name (letters, digits, space . _ - ( ))')
    if len(p) > PATH_MAX: raise BrainError(f'a path is at most {PATH_MAX} characters')
    return p


def clean_text(v):
    t = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', str(v if v is not None else '')).replace('\r\n', '\n')
    if len(t.encode()) > FILE_MAX: raise BrainError(f'a note is at most {FILE_MAX // 1024} KB; split it into several files')
    return t


async def default_of(A, T, staff):
    d = await prefs(A).find_one({'tenant_id': T, 'staff': staff}) or {}
    return d['default'] if d.get('default') in KINDS else 'personal'


async def which(A, T, staff, v, allow_all=False):
    """-> (kind, key) of the brain a request names: key is 'company' or 'agent:<staff>'."""
    v = str(v or '').strip().lower() or await default_of(A, T, staff)
    if allow_all and v == 'all': return 'all', None
    if v not in KINDS: raise BrainError('brain is personal or company' + (' (or all)' if allow_all else ''))
    return v, 'company' if v == 'company' else f'agent:{staff}'


def by_of(A, tok):
    chat = tok.get('chat') or {}
    b = next((x for x in getattr(A, 'BOTS', []) if x.get('id') == tok['staff']), None) or {}
    name = (b.get('staffList') or [{}])[0].get('name') or b.get('name') or tok['staff']
    return name + (f" · for {chat['by']}" if chat.get('by') else '')


def row(d, kind):
    return {'path': d['path'], 'brain': kind, 'size': d.get('size', 0), 'updated': d.get('updated'), 'by': d.get('by') or ''}


async def usage(A, T, key):
    n = b = 0
    async for d in coll(A).find({'tenant_id': T, 'brain': key}, {'size': 1}): n += 1; b += d.get('size', 0)
    return n, b


async def room(A, T, key, add_files, add_bytes, kind):
    n, b = await usage(A, T, key)
    if n + add_files > BRAIN_FILES: raise BrainError(f'the {kind} brain holds at most {BRAIN_FILES} files; merge or delete some first', 429)
    if b + add_bytes > BRAIN_BYTES: raise BrainError(f'the {kind} brain holds at most {BRAIN_BYTES // 1024 // 1024} MB; trim or delete notes first', 429)


def snippets(text, q):
    ql, out = q.lower(), []
    for i, line in enumerate(text.split('\n'), 1):
        if ql in line.lower():
            out.append({'line': i, 'text': line.strip()[:SNIPPET_LEN]})
            if len(out) >= SNIPPETS: break
    return out


# ---------------------------------------------------------------- the agent's API (skill token, scope brain)
async def api(A, req, p, method, tok):
    T, staff, J = tok['tenant_id'], tok['staff'], A.J
    q = req.query_params
    try:
        if p == '/api/agent/brain/settings':
            if method == 'GET': return J(200, {'default': await default_of(A, T, staff)})
            if method != 'PUT': return J(405, {'error': 'method not allowed'})
            o = await A.jbody(req, 2000); v = str((o if isinstance(o, dict) else {}).get('default') or '').strip().lower()
            if v not in KINDS: raise BrainError('default is personal or company')
            await prefs(A).update_one({'tenant_id': T, 'staff': staff}, {'$set': {'default': v, 'updated': now_ms()}}, upsert=True)
            return J(200, {'default': v})

        if p == '/api/agent/brain':
            if method != 'GET': return J(405, {'error': 'method not allowed'})
            kind, key = await which(A, T, staff, q.get('brain'))
            files = [row(d, kind) async for d in coll(A).find({'tenant_id': T, 'brain': key}, {'_id': 0, 'text': 0}).sort('path', 1)]
            return J(200, {'brain': kind, 'default': await default_of(A, T, staff), 'files': files,
                           'used': {'files': len(files), 'bytes': sum(f['size'] for f in files)},
                           'limits': {'files': BRAIN_FILES, 'bytes': BRAIN_BYTES, 'file_bytes': FILE_MAX}})

        if p == '/api/agent/brain/search':
            if method != 'GET': return J(405, {'error': 'method not allowed'})
            s = str(q.get('q') or '').strip()
            if not s: raise BrainError('q is required')
            if len(s) > 200: raise BrainError('q is at most 200 characters')
            kind, key = await which(A, T, staff, q.get('brain'), allow_all=True)
            keys = {'company': 'company', f'agent:{staff}': 'personal'} if kind == 'all' else {key: kind}
            rx = {'$regex': re.escape(s), '$options': 'i'}
            found = {'tenant_id': T, 'brain': {'$in': list(keys)}, '$or': [{'path': rx}, {'text': rx}]}
            hits = [{**row(d, keys[d['brain']]), 'matches': snippets(d.get('text') or '', s)}
                    async for d in coll(A).find(found, {'_id': 0}).sort('updated', -1).limit(SEARCH_MAX + 1)]
            return J(200, {'query': s, 'results': hits[:SEARCH_MAX], 'more': len(hits) > SEARCH_MAX})

        if p == '/api/agent/brain/move':
            if method != 'POST': return J(405, {'error': 'method not allowed'})
            o = await A.jbody(req, 4000); o = o if isinstance(o, dict) else {}
            kind, key = await which(A, T, staff, o.get('brain'))
            a, b = norm_path(o.get('from')), norm_path(o.get('to'))
            if a == b: raise BrainError('from and to are the same')
            if not await coll(A).find_one({'tenant_id': T, 'brain': key, 'path': a}): raise BrainError(f'no note {a} in the {kind} brain', 404)
            if await coll(A).find_one({'tenant_id': T, 'brain': key, 'path': b}): raise BrainError(f'{b} already exists in the {kind} brain', 409)
            await coll(A).update_one({'tenant_id': T, 'brain': key, 'path': a}, {'$set': {'path': b, 'updated': now_ms(), 'by': by_of(A, tok)}})
            return J(200, {'moved': {'from': a, 'to': b}, 'brain': kind})

        if p != '/api/agent/brain/file': return J(404, {'error': 'unknown second-brain endpoint'})
        if method == 'PUT':
            o = await A.jbody(req, FILE_MAX * 2 + 4000); o = o if isinstance(o, dict) else {}
            kind, key = await which(A, T, staff, o.get('brain'))
            path, text, mode = norm_path(o.get('path')), clean_text(o.get('text')), str(o.get('mode') or 'write')
            if mode not in ('write', 'append', 'create'): raise BrainError('mode is write, append or create')
            ref = {'tenant_id': T, 'brain': key, 'path': path}
            cur = await coll(A).find_one(ref)
            if cur and mode == 'create': raise BrainError(f'{path} already exists in the {kind} brain (read it, then write or append)', 409)
            if mode == 'append' and cur:
                old = cur.get('text') or ''
                text = clean_text(old + ('' if not old or old.endswith('\n') else '\n') + text)
            size = len(text.encode())
            await room(A, T, key, 0 if cur else 1, size - (cur or {}).get('size', 0), kind)
            upd = {'text': text, 'size': size, 'updated': now_ms(), 'by': by_of(A, tok)}
            await coll(A).update_one(ref, {'$set': upd, '$setOnInsert': {'created': upd['updated']}}, upsert=True)
            return J(200 if cur else 201, {'saved': row({**ref, **upd}, kind), 'created': not cur})
        if method not in ('GET', 'DELETE'): return J(405, {'error': 'method not allowed'})
        kind, key = await which(A, T, staff, q.get('brain'))
        path = norm_path(q.get('path'))
        ref = {'tenant_id': T, 'brain': key, 'path': path}
        d = await coll(A).find_one(ref, {'_id': 0})
        if not d: raise BrainError(f'no note {path} in the {kind} brain (list shows them all)', 404)
        if method == 'DELETE':
            await coll(A).delete_one(ref); return J(200, {'deleted': path, 'brain': kind})
        return J(200, {**row(d, kind), 'text': d.get('text') or ''})
    except BrainError as x: return J(x.code, {'error': str(x)})
