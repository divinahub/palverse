"""Agent Settings → Files & devices → Workspace: the agent's files on the agent host, for the workspace's owner and admins
(docs/agent-workspace.md). Browse, download a file, export a folder or everything as a zip, import a zip.

/api/wiring/<staff>/workspace ?path=            one folder, the tree and the totals
                  /workspace/file ?path=        download a file
                  /workspace/text ?path=        GET a text file to edit, PUT {path, text} save it (AGENT.md keeps its versions)
                  /workspace/rename             POST {path, to}: a new name in the same folder; /workspace/delete POST {path}: one file
                                                (AGENT.md is never renamed or deleted)
                  /workspace/export ?path=      download a folder (or everything) as a zip
                  /workspace/imports            POST {path, size, overwrite} -> {id}; then /imports/<id>: PUT ?offset= raw pieces,
                                                POST unpack, GET progress, DELETE cancel
The files stream through: nothing is kept here. The agent host does all path checks (sitebuilder/service/workspace_files.py).

/api/wiring/_/company-brain…  the same, for the workspace's company brain (staff None; docs/agent-brain.md): no import, and a save
                  sends the mtime the note was opened with, so a note an agent changed meanwhile is not overwritten (409)."""
import asyncio, json, re, time, urllib.error, urllib.parse, urllib.request

PIECE = 8 * 1024 * 1024  # one upload request; the proxies in front of both servers cap a request's size
IMPORT = re.compile(r'/workspace/imports/(wi_[0-9a-f]{24})')


def call(cfg, method, path, data=None, ctype='application/json', timeout=60):
    """-> (status, open response | parsed JSON error)"""
    rq = urllib.request.Request(cfg['url'].rstrip('/') + '/agents' + path, method=method, data=data,
                                headers={'authorization': 'Bearer ' + cfg['token'], 'content-type': ctype})
    try: r = urllib.request.urlopen(rq, timeout=timeout); return r.status, r
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read())
        except Exception: d = {}
        if isinstance(d, dict) and d.get('error'): return e.code, d
        if e.code == 404: return 503, {'error': 'The agent server needs an update before Workspace works. Ask Palverse.'}  # an older one: no such route
        return e.code, {'error': 'The agent server could not do that. Try again.'}
    except Exception: return 503, {'error': 'The agent host is unreachable right now.'}


def call_json(*a, **k):
    code, r = call(*a, **k)
    if isinstance(r, dict): return code, r
    with r: return code, json.loads(r.read() or b'{}')


def pieces(r):
    with r:
        while b := r.read(256 * 1024): yield b


async def owner_api(A, req, sub, method, T, staff, email):
    """staff None: the company brain (sub still '/workspace…')."""
    if getattr(A, 'SELF_HOSTED', False) and (sub == '/workspace/export' or sub.startswith('/workspace/imports')):
        return A.J(404, {'error': 'Export and import are not part of this edition.'})
    if staff is None and sub.startswith('/workspace/imports'): return A.J(404, {'error': 'Notes are not imported here.'})
    import remote_agents as RAG
    cfg = RAG.config(A)
    if not cfg: return A.J(503, {'error': 'The agent host is not configured.'})
    base, q = f'/agent/{T}/{staff}/workspace' if staff else f'/tenant/{T}/company-brain', urllib.parse.urlencode({'path': str(req.query_params.get('path') or '')})
    ask = lambda m, p, data=None, **k: asyncio.to_thread(call_json, cfg, m, base + p, data, **k)
    if method == 'GET' and sub == '/workspace':
        return A.J(*await ask('GET', '?' + q))
    if sub == '/workspace/text' and method == 'GET': return A.J(*await ask('GET', '/text?' + q))
    if (sub == '/workspace/text' and method == 'PUT') or (sub in ('/workspace/rename', '/workspace/delete') and method == 'POST'):
        o = await A.jbody(req, 2 * 1024 * 1024 + 10000)
        if not isinstance(o, dict): return A.J(400, {'error': 'Invalid request.'})
        if sub == '/workspace/text' and isinstance(o.get('text'), str):
            import resource_limits as RL  # a larger file counts against the workspace's space
            if (r := await RL.block(A, T, 'disk', len(o['text'].encode()))): return r
        body = {'tenant': T, 'path': str(o.get('path') or ''), 'by': email, **({'text': o.get('text')} if sub.endswith('text') else {}), **({'to': o.get('to')} if sub.endswith('rename') else {}),
                **({'mtime': o['mtime']} if sub.endswith('text') and isinstance(o.get('mtime'), int) and not isinstance(o.get('mtime'), bool) else {})}
        return A.J(*await ask('PUT' if sub.endswith('text') else 'POST', sub.removeprefix('/workspace'), json.dumps(body).encode()))
    if method == 'GET' and sub in ('/workspace/file', '/workspace/export'):
        from fastapi.responses import StreamingResponse
        code, r = await asyncio.to_thread(call, cfg, 'GET', base + sub.removeprefix('/workspace') + '?' + q, None, 'application/json', 120)
        if isinstance(r, dict): return A.J(code, r)
        last = str(req.query_params.get('path') or '').rstrip('/').rsplit('/', 1)[-1]
        if sub.endswith('export'):
            who = re.sub(r'[^A-Za-z0-9_-]+', '-', staff).strip('-') + '-workspace' if staff else 'company-brain'
            last = f'{last or who}-{time.strftime("%Y%m%d")}.zip'
        hdr = {'content-disposition': f"attachment; filename*=UTF-8''{urllib.parse.quote(last, safe='')}", 'cache-control': 'private, no-store',
               'x-content-type-options': 'nosniff', 'content-security-policy': "sandbox; default-src 'none'"}  # always a download: never runs on palverse.io
        if n := r.headers.get('content-length'): hdr['content-length'] = n
        return StreamingResponse(pieces(r), media_type='application/octet-stream', headers=hdr)
    if method == 'POST' and sub == '/workspace/imports':
        o = await A.jbody(req, 8000)
        if not isinstance(o, dict): return A.J(400, {'error': 'Invalid request.'})
        import resource_limits as RL  # the zip counts against the workspace's 1 GB (unpacked it is usually larger)
        if (r := await RL.block(A, T, 'disk', o.get('size') if isinstance(o.get('size'), int) else 0)): return r
        body = {'tenant': T, 'path': o.get('path') or '', 'size': o.get('size'), 'overwrite': o.get('overwrite') is True, 'by': email}
        code, d = await ask('POST', '/imports', json.dumps(body).encode())
        return A.J(code, d | ({'piece': PIECE} if code == 200 else {}))
    if m := IMPORT.fullmatch(sub):
        one = '/imports/' + m[1]
        if method == 'PUT':
            off = str(req.query_params.get('offset') or '0')
            if not re.fullmatch(r'\d{1,12}', off): return A.J(400, {'error': 'Invalid offset.'})
            raw = bytearray()
            async for b in req.stream():
                raw += b
                if len(raw) > PIECE: return A.J(413, {'error': 'That piece is too large.'})
            return A.J(*await ask('PUT', f'{one}?offset={off}', bytes(raw), ctype='application/octet-stream', timeout=120))
        if method in ('GET', 'POST', 'DELETE'):
            code, d = await ask(method, one, b'' if method == 'POST' else None)
            if code == 200 and d.pop('fresh', False): await tell(A, T, staff, d, email)
            return A.J(code, d)
    return A.J(404, {'error': 'Unknown workspace request.'})


async def tell(A, T, staff, d, email):
    """The agent did not see the files arrive: one note in its chats."""
    import staff_wiring as SW
    r, where = d.get('result') or {}, d.get('path') or 'its workspace'
    if n := r.get('added', 0) + r.get('replaced', 0):
        try: SW.announce(A, T, staff, f'📁 {n:,} file{"" if n == 1 else "s"} imported into {where}' + (f' ({r["replaced"]:,} replaced)' if r.get('replaced') else ''), email)
        except Exception as e: print('workspace import notice', type(e).__name__, flush=True)
