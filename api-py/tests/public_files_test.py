"""An agent's public files (public_files.py): publish from the agent (owner/admin or an automation only), a public link that
serves the bytes (range requests), only safe types inline (HTML/SVG download, nosniff + sandbox CSP), size limits, remove.
Run: PV_SRV=api-py python api-py/tests/public_files_test.py"""
import asyncio, json, os, sys, tempfile, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
os.environ['PV_FILES_DIR'] = tempfile.mkdtemp()
from mongomock_motor import AsyncMongoMockClient
import public_files as PF


class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()


class Req:
    def __init__(s, body=b'', query=None, headers=None): s._b, s.query_params, s.headers = body, query or {}, headers or {}
    async def stream(s): yield s._b


def body(r): return json.loads(r.body)


async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], BASE='https://palverse.io', ORIGINS=('https://palverse.io',), J=Resp)
    tok = lambda role: {'tenant_id': 't1', 'staff': 'max', 'chat': {'by': 'Ada', 'role': role}}
    up = lambda role, name, data: PF.agent_api(A, Req(data, {'name': name}), '/files', 'POST', tok(role))
    assert (await up('member', 'a.mp4', b'x')).status_code == 403  # a member in a group cannot make files public
    r = await up('owner', '../Atlas chart video (final).MP4', b'\x00\x00\x00 ftypmp4 video bytes')
    f = body(r)['file']
    assert r.status_code == 201 and f['url'].startswith('https://palverse.io/f/') and f['url'].endswith('/Atlas-chart-video-final.mp4') and f['mime'] == 'video/mp4'
    assert (await up('automation', 'r.pdf', b'%PDF')).status_code == 201  # an automation the owner set up may publish
    lst = body(await PF.agent_api(A, Req(), '/files', 'GET', tok('member')))['files']
    assert [x['name'] for x in lst] == ['r.pdf', '../Atlas chart video (final).MP4']

    path = f['url'][len('https://palverse.io'):]
    r = await PF.serve(A, Req(), path, 'GET')
    assert r.status_code == 200 and r.media_type == 'video/mp4' and r.headers['content-disposition'].startswith('inline')
    assert r.headers['x-content-type-options'] == 'nosniff' and 'sandbox' in r.headers['content-security-policy']
    assert (await PF.coll(A).find_one({'id': f['id']}))['downloads'] == 1
    assert (await PF.serve(A, Req(), path.rsplit('/', 1)[0] + '/other.mp4', 'GET')).status_code == 404  # the name must match
    assert (await PF.serve(A, Req(), '/f/' + 'x' * 24 + '/a.mp4', 'GET')).status_code == 404

    h = body(await up('admin', 'page.html', b'<script>alert(1)</script>'))['file']
    r = await PF.serve(A, Req(), h['url'][len('https://palverse.io'):], 'GET')
    assert r.media_type == 'application/octet-stream' and r.headers['content-disposition'].startswith('attachment')  # never runs on palverse.io

    PF.FILE_MAX = 10
    assert (await up('owner', 'big.bin', b'x' * 11)).status_code == 413
    PF.FILE_MAX = 100; PF.RL.LIMITS['disk'] = 40; PF.RL.forget('t1')
    assert (await up('owner', 'more.bin', b'x' * 30)).status_code == 413  # the workspace quota

    assert (await PF.agent_api(A, Req(), f'/files/{f["id"]}', 'DELETE', tok('member'))).status_code == 403
    assert (await PF.agent_api(A, Req(), f'/files/{f["id"]}', 'DELETE', tok('owner'))).status_code == 200
    assert (await PF.serve(A, Req(), path, 'GET')).status_code == 404  # the link stops working
    o = body(await PF.owner_api(A, '/files', 'GET', 't1', 'max'))
    assert len(o['files']) == 2 and o['used'] > 0
    assert (await PF.owner_api(A, f'/files/{h["id"]}', 'DELETE', 't1', 'max')).status_code == 200
    print('public_files_test ok')

asyncio.run(main())
