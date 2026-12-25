"""Agent Settings → Workspace (workspace_files.py), against a small fake agent host: listing, downloads that never run on our
domain, export names, upload pieces, one notice per import, and people only (an agent is refused).
Run: PV_SRV=api-py python api-py/tests/workspace_files_test.py"""
import asyncio, http.server, json, os, sys, threading, types, urllib.parse; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
import remote_agents as RAG, staff_wiring as SW, workspace_files as WSF, resource_limits as RL

SEEN, STATE, ID = [], {'polls': 0}, 'wi_' + 'a' * 24


class Host(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do(self):
        body = self.rfile.read(int(self.headers.get('content-length') or 0))
        SEEN.append((self.command, self.path, self.headers['authorization'], body))
        u = urllib.parse.urlsplit(self.path); p = u.path.removeprefix('/agents/agent/t1/alex/workspace'); q = dict(urllib.parse.parse_qsl(u.query))
        code, o = 200, {'ok': True}
        if p == '/file' and q['path'] == 'gone.txt': code, o = 404, {'error': 'That file is no longer there.'}
        elif p in ('/file', '/export'): o = b'<script>x</script>'
        elif p == '/imports': o = {'id': ID} if json.loads(body)['size'] < 100 else {'error': 'Too big.'}; code = 200 if 'id' in o else 413
        elif p == '/imports/' + ID and self.command == 'GET':
            STATE['polls'] += 1; o = {'status': 'done', 'path': 'docs', 'result': {'added': 2, 'replaced': 1, 'kept': 0}, 'fresh': STATE['polls'] == 1}
        elif p == '' and q['path'] == 'old-host': code, o = 404, {'detail': 'Not Found'}
        elif p == '': o = {'path': q['path'], 'entries': [], 'folders': []}
        raw = o if isinstance(o, bytes) else json.dumps(o).encode()
        self.send_response(code); self.send_header('content-length', str(len(raw))); self.end_headers(); self.wfile.write(raw)
    do_GET = do_POST = do_PUT = do_DELETE = do


class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()


class Req:
    def __init__(s, raw=b'', **q): s.raw, s.query_params = raw, q
    async def stream(s):
        for i in range(0, len(s.raw), 1 << 20): yield s.raw[i:i + (1 << 20)]


async def main():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Host); threading.Thread(target=srv.serve_forever, daemon=True).start()
    async def jbody(req, lim=8192): return json.loads(req.raw)
    A = types.SimpleNamespace(J=Resp, jbody=jbody)
    async def disk_ok(A, T, what, adding=0): return None if adding < 10 ** 9 else Resp(507, {'error': 'storage full'})
    RL.block = disk_ok  # the workspace's 1 GB (resource_limits_test checks the counting)
    RAG.config = lambda A, *a: {'url': f'http://127.0.0.1:{srv.server_port}', 'token': 'tok'}
    told = []; SW.announce = lambda A, T, s, change, by=None: told.append((T, s, change, by))
    api = lambda method, sub, raw=b'', **q: WSF.owner_api(A, Req(raw, **q), '/workspace' + sub, method, 't1', 'alex', 'ada@x.io')
    js = lambda r: (r.status_code, json.loads(r.body))

    assert js(await api('GET', '', path='a b/ç&x=1')) == (200, {'path': 'a b/ç&x=1', 'entries': [], 'folders': []})
    assert SEEN[-1][2] == 'Bearer tok'
    code, o = js(await api('GET', '', path='old-host')); assert code == 503 and 'needs an update' in o['error'], o

    # a download is always an attachment of plain bytes, whatever the file is called
    r = await api('GET', '/file', path='docs/évil\r\nx".html')
    assert r.media_type == 'application/octet-stream' and r.headers['content-disposition'] == "attachment; filename*=UTF-8''%C3%A9vil%0D%0Ax%22.html", r.headers
    assert r.headers['x-content-type-options'] == 'nosniff' and 'sandbox' in r.headers['content-security-policy'] and r.headers['content-length'] == '18'
    assert b''.join([b async for b in r.body_iterator]) == b'<script>x</script>'
    assert js(await api('GET', '/file', path='gone.txt')) == (404, {'error': 'That file is no longer there.'})
    assert 'alex-workspace-20' in (await api('GET', '/export')).headers['content-disposition']
    assert "''docs-20" in (await api('GET', '/export', path='a/docs')).headers['content-disposition']

    # import: the host decides; a piece is at most PIECE; anything but true means keep existing files
    code, o = js(await api('POST', '/imports', json.dumps({'path': 'docs', 'size': 9, 'overwrite': 'yes', 'tenant': 't2', 'by': 'zoe'}).encode()))
    assert (code, o) == (200, {'id': ID, 'piece': WSF.PIECE}); sent = json.loads(SEEN[-1][3])
    assert (sent['tenant'], sent['by'], sent['overwrite']) == ('t1', 'ada@x.io', False), sent
    assert js(await api('POST', '/imports', b'{"size": 500}')) == (413, {'error': 'Too big.'})
    n = len(SEEN); assert js(await api('POST', '/imports', b'{"size": 2000000000}')) == (507, {'error': 'storage full'}) and len(SEEN) == n  # never reaches the agent host
    n = len(SEEN); one = '/imports/' + ID
    assert (await api('PUT', one, bytes(WSF.PIECE + 1), offset='0')).status_code == 413
    assert (await api('PUT', one, b'x', offset='-1')).status_code == 400 and len(SEEN) == n, 'never reached the host'
    assert (await api('PUT', one, b'zipbytes', offset='8')).status_code == 200 and SEEN[-1][1].endswith('?offset=8') and SEEN[-1][3] == b'zipbytes'
    for bad in ('/imports/../x', '/imports/wi_1', '/other'): assert (await api('GET', bad)).status_code == 404 and len(SEEN) == n + 1
    for _ in range(2):  # told once, however often the page asks
        code, o = js(await api('GET', one)); assert code == 200 and 'fresh' not in o
    assert told == [('t1', 'alex', '📁 3 files imported into docs (1 replaced)', 'ada@x.io')], told

    # the company brain: the tenant's folder on the host, no import, a save passes on the mtime it was opened with (an int only)
    cb = lambda method, sub, raw=b'', **q: WSF.owner_api(A, Req(raw, **q), '/workspace' + sub, method, 't1', None, 'ada@x.io')
    n = len(SEEN); assert js(await cb('GET', '', path='faq'))[0] == 200 and SEEN[-1][1] == '/agents/tenant/t1/company-brain?path=faq'
    assert js(await cb('PUT', '/text', json.dumps({'path': 'faq/q.md', 'text': 'Q', 'mtime': 123, 'tenant': 't2'}).encode()))[0] == 200
    assert SEEN[-1][:2] == ('PUT', '/agents/tenant/t1/company-brain/text') and json.loads(SEEN[-1][3]) == {'tenant': 't1', 'path': 'faq/q.md', 'by': 'ada@x.io', 'text': 'Q', 'mtime': 123}
    await cb('PUT', '/text', json.dumps({'path': 'q.md', 'text': 'Q', 'mtime': True}).encode()); assert 'mtime' not in json.loads(SEEN[-1][3])
    assert 'company-brain-20' in (await cb('GET', '/export')).headers['content-disposition']
    n = len(SEEN); assert js(await cb('POST', '/imports', b'{"size": 9}'))[0] == 404 and len(SEEN) == n  # notes are not imported

    RAG.config = lambda A, *a: {'url': 'http://127.0.0.1:1', 'token': 'x'}
    assert js(await api('GET', '')) == (503, {'error': 'The agent host is unreachable right now.'})
    print('workspace_files_test ok')


asyncio.run(main())
