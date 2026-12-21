"""An agent's public files (docs/agent-public-files.md). Set 2026-12-09.

An agent publishes a file from its workspace (skill agent-tools: manage.py publish) and gets a permanent public link,
https://palverse.io/f/<random>/<name>, for Buffer, email or anyone: no login. Files are kept on the Palverse server (blobstore,
kind agent_files) until the owner or the agent removes them. Agent Settings → 🌐 Public files lists them per agent.

Safety: the link is unguessable; files are served from palverse.io, so only types that cannot run script open in the browser
(images, video, audio, PDF, plain text); everything else (HTML, SVG, scripts, office files…) downloads as an attachment, always with
nosniff and a sandbox CSP. Only an owner or admin talking to the agent (or an automation they set up) may publish or remove.
"""
import mimetypes, re, secrets, time, urllib.parse
import resource_limits as RL

FILE_MAX = 100 * 1024 * 1024        # per file
INLINE = {'image/png', 'image/jpeg', 'image/gif', 'image/webp', 'video/mp4', 'video/webm', 'video/quicktime', 'audio/mpeg', 'audio/mp4',
          'audio/ogg', 'audio/wav', 'audio/webm', 'application/pdf', 'text/plain', 'text/csv'}  # open in the browser; the rest downloads
PUBLISH_ROLES = ('owner', 'admin', 'automation')


class FileError(ValueError):
    def __init__(self, msg, code=400): super().__init__(msg); self.code = code


def now_ms(): return int(time.time() * 1000)
def coll(A): return A.db.agent_files


async def ensure_indexes(A):
    await coll(A).create_index('id', unique=True)
    await coll(A).create_index('pub', unique=True)
    await coll(A).create_index([('tenant_id', 1), ('staff', 1), ('created', -1)])


def safe_name(name):
    """The file's name for its link: letters, digits, dot, dash, underscore; keeps the extension."""
    base = str(name or 'file').replace('\\', '/').rsplit('/', 1)[-1]
    stem, _, ext = base.rpartition('.') if '.' in base else (base, '', '')
    stem = re.sub(r'[^A-Za-z0-9._-]+', '-', stem).strip('-.')[:60] or 'file'
    ext = re.sub(r'[^A-Za-z0-9]', '', ext)[:8].lower()
    return f'{stem}.{ext}' if ext else stem


def link(A, f): return f'{A.ORIGINS[0] if getattr(A, "ORIGINS", None) else A.BASE}/f/{f["pub"]}/{urllib.parse.quote(f["slug"])}'


def pub(A, f):
    return {'id': f['id'], 'name': f['name'], 'url': link(A, f), 'size': f['size'], 'mime': f['mime'], 'created': f['created'],
            'by': f.get('by'), 'downloads': f.get('downloads', 0), 'agent': f['staff']}


async def publish(A, T, staff, name, data, by):
    import blobstore as BS
    if not data: raise FileError('the file is empty')
    if len(data) > FILE_MAX: raise FileError(f'files can be at most {FILE_MAX // 1048576} MB', 413)
    # the workspace's 1 GB of storage, shared with its agents' workspaces and media (resource_limits.py)
    try: await RL.check(A, T, 'disk', len(data))
    except RL.LimitError as e: raise FileError(str(e), 413)
    slug = safe_name(name)
    ext = slug.rsplit('.', 1)[-1].lower() if '.' in slug else ''
    fid = 'pf_' + secrets.token_hex(8)
    rel = await BS.put('agent_files', fid, data, ext if re.fullmatch(r'[a-z0-9]{2,5}', ext) else 'bin')
    f = {'id': fid, 'tenant_id': T, 'staff': staff, 'name': str(name or slug)[:200], 'slug': slug, 'pub': secrets.token_urlsafe(18),
         'file': rel, 'size': len(data), 'mime': mimetypes.guess_type(slug)[0] or 'application/octet-stream', 'created': now_ms(), 'by': by, 'downloads': 0}
    await coll(A).insert_one(dict(f)); RL.forget(T)
    return pub(A, f)


async def remove(A, f):
    import blobstore as BS
    await coll(A).delete_one({'id': f['id']}); await BS.remove(f['file'])


async def serve(A, req, p, method):
    """GET|HEAD /f/<pub>/<name>: the public file (range requests work, so videos stream)."""
    import blobstore as BS
    from fastapi.responses import FileResponse
    m = re.fullmatch(r'/f/([A-Za-z0-9_-]{20,40})/([^/]{1,200})', p)
    f = await coll(A).find_one({'pub': m[1]}) if m else None
    if not f or urllib.parse.unquote(m[2]) != f['slug']: return A.J(404, {'error': 'not found'})
    inline = f['mime'] in INLINE
    mime = f['mime'] if inline else 'application/octet-stream'
    disposition = ('inline' if inline else 'attachment') + f"; filename*=UTF-8''{urllib.parse.quote(f['slug'])}"
    path = BS.local(f['file'])
    # in R2 (docs/storage-migration.md): a short-lived signed link on the R2 host, which has no Palverse cookies
    url = None if path else await BS.signed_url(f['file'], mime, disposition)
    if not path and not url: return A.J(404, {'error': 'not found'})
    if method == 'GET' and 'range' not in {k.lower() for k in req.headers.keys()}:
        await coll(A).update_one({'id': f['id']}, {'$inc': {'downloads': 1}, '$set': {'last_at': now_ms()}})
    if url:
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url, 302, headers={'cache-control': 'no-store', 'referrer-policy': 'no-referrer'})
    hdr = {'x-content-type-options': 'nosniff', 'content-security-policy': "sandbox; default-src 'none'; media-src 'self'; img-src 'self'",
           'cache-control': 'public, max-age=86400', 'access-control-allow-origin': '*', 'referrer-policy': 'no-referrer',
           'content-disposition': disposition}
    return FileResponse(path, media_type=mime, headers=hdr)  # Starlette answers HEAD without the body itself


# ---------------------------------------------------------------- the agent (skill agent-tools, scope manage): /api/agent/manage/files[...]
async def agent_api(A, req, sub, method, tok):
    """/files (GET list, POST raw bytes ?name=…: publish) · /files/<id> (DELETE)."""
    T, staff, chat = tok['tenant_id'], tok['staff'], tok.get('chat') or {}
    J = A.J
    try:
        if sub == '/files' and method == 'GET':
            return J(200, {'files': [pub(A, f) async for f in coll(A).find({'tenant_id': T, 'staff': staff}).sort([('created', -1), ('_id', -1)]).limit(200)]})
        if chat.get('role') not in PUBLISH_ROLES:
            raise FileError('only the workspace owner or an admin can make files public; tell the person to ask them', 403)
        who = f"{chat.get('by') or 'someone'} · {chat.get('role')}"
        if sub == '/files' and method == 'POST':
            name = str(req.query_params.get('name') or '').strip()
            if not name: raise FileError('give the file name (?name=)')
            raw = b''
            async for chunk in req.stream():
                raw += chunk
                if len(raw) > FILE_MAX: raise FileError(f'files can be at most {FILE_MAX // 1048576} MB', 413)
            return J(201, {'file': await publish(A, T, staff, name, raw, who),
                           'note': 'Anyone with the link can open or download the file. Remove it when it is no longer needed.'})
        m = re.fullmatch(r'/files/(pf_[0-9a-f]{16})', sub)
        if m and method == 'DELETE':
            f = await coll(A).find_one({'tenant_id': T, 'staff': staff, 'id': m[1]})
            if not f: raise FileError('no public file with that id (list them first)', 404)
            await remove(A, f); return J(200, {'deleted': m[1]})
        return J(404, {'error': 'unknown files endpoint'})
    except FileError as e: return J(e.code, {'error': str(e)})


# ---------------------------------------------------------------- Agent Settings (owner/admin): /api/wiring/<staff>/files[...]
async def owner_api(A, sub, method, T, staff):
    J = A.J
    if sub == '/files' and method == 'GET':
        used = sum([x.get('size', 0) async for x in coll(A).find({'tenant_id': T}, {'size': 1})])
        return J(200, {'files': [pub(A, f) async for f in coll(A).find({'tenant_id': T, 'staff': staff}).sort([('created', -1), ('_id', -1)]).limit(500)],
                       'used': used, 'limit': (await RL.limits(A, T))['disk'], 'file_max': FILE_MAX})  # the workspace's whole storage (resource_limits.py)
    m = re.fullmatch(r'/files/(pf_[0-9a-f]{16})', sub)
    if m and method == 'DELETE':
        f = await coll(A).find_one({'tenant_id': T, 'staff': staff, 'id': m[1]})
        if not f: return J(404, {'error': 'That file is already gone.'})
        await remove(A, f); return J(200, {'deleted': m[1]})
    return J(404, {'error': 'Unknown files request.'})
