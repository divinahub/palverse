"""Remote Agents proxy: platform-owner gate, allowed routes, tenant tagging and timeouts. No network, no app import."""
import asyncio, json, os, sys, types
from pathlib import Path
sys.path.insert(0, os.environ.get('PV_SRV', str(Path(__file__).parents[1])))
import remote_agents as RAG

class Resp:
    def __init__(self, code, o): self.status_code, self.body = code, json.dumps(o).encode()

class Req:
    def __init__(self, data=None, query=None): self.data, self.query_params = data, query or {}

def make_A(configured=True):
    calls = []
    async def jbody(req, lim=8192): return req.data
    def _sbx(method, path, body, raw, cfg, label, timeout):
        calls.append((method, path, body, timeout))
        if path == '/agents/status': return 200, {'grid': {'ok': True}, 'claude': {'installed': True}}, None
        return 200, {'ok': True, 'path': path}, None
    if configured: os.environ.update(PV_AGENT_URL='x', PV_AGENT_TOKEN='t')  # the agent service this Palverse talks to
    else: os.environ.pop('PV_AGENT_URL', None); os.environ.pop('PV_AGENT_TOKEN', None)
    A = types.SimpleNamespace(OWNER_EMAIL='noreply@palverse.io', J=Resp, jbody=jbody, _sbx=_sbx, SEC='/nonexistent-secrets')
    return A, calls

async def main():
    A, calls = make_A()
    call = lambda path, method='GET', data=None, email='noreply@palverse.io', query=None: RAG.api(A, Req(data, query), '/api/ra' + path, method, email, 'palverse', 'owner')
    # only the platform owner, even a workspace owner is refused
    assert (await call('', email='someone@else.com')).status_code == 403 and not calls
    status = json.loads((await call('')).body)
    assert status['configured'] and status['tenant'] == 'palverse' and status['grid']['ok'] and 'service' not in status
    full = json.loads((await call('', query={'details': '1'})).body)
    assert calls[-1][1] == '/agents/status?details=1' and full['service']['url'] == 'x' and 'PV_AGENT_URL' in full['service']['source']
    assert 't' not in json.dumps(full['service']).replace('"', ' ').split()  # the token value never appears
    # POST bodies get the current workspace as tenant (a client-sent tenant is overwritten)
    await call('/chrome', 'POST', {'label': 'research', 'tenant': 'evil'})
    assert calls[-1][:3] == ('POST', '/agents/chrome', {'label': 'research', 'tenant': 'palverse'}) and calls[-1][3] == 200
    sid = 'a' * 32
    await call(f'/chrome/{sid}/open', 'POST', {'url': 'https://example.com'})
    assert calls[-1][1] == f'/agents/chrome/{sid}/open' and calls[-1][2]['tenant'] == 'palverse'
    for path in (f'/chrome/{sid}/text', f'/chrome/{sid}/screenshot'): await call(path); assert calls[-1][1] == '/agents' + path
    await call('/chrome', query={'details': '0'}); assert calls[-1][1] == '/agents/chrome?details=0'
    await call('/chrome'); assert calls[-1][1] == '/agents/chrome?details=1'
    await call(f'/chrome/{sid}', 'DELETE'); assert calls[-1][:2] == ('DELETE', f'/agents/chrome/{sid}')
    await call(f'/claude/ra_0123456789ab', query={'after': '7'}); assert calls[-1][1] == '/agents/claude/ra_0123456789ab?after=7'
    assert (await call('/claude/ra_0123456789ab', query={'after': 'x'})).status_code == 400
    await call('/claude/ra_0123456789ab/stop', 'POST'); assert calls[-1][2] == {'tenant': 'palverse'}
    await call('/usage/server')
    assert calls[-1][:3] == ('POST', '/agents/usage', {'tenant': 'palverse'})
    async def find_brain(query):
        assert query == {'id': 'brain_' + sid, 'type': 'claude_code'}
        return {'auth': 'credentials_file'}
    A.db = types.SimpleNamespace(staff_brains=types.SimpleNamespace(find_one=find_brain))
    await call('/usage/brain_' + sid)
    assert calls[-1][:3] == ('POST', '/agents/usage', {'tenant': 'palverse', 'brain': {
        'profile': 'brain_' + sid, 'auth': 'credentials_file'}})
    # anything outside the list is refused before it reaches the agent host
    n = len(calls)
    for path, method in (('/chrome/../../sites', 'GET'), ('/chrome/abc/open', 'POST'), ('/claude/ra_0123456789ab', 'PUT'), ('/status/x', 'GET'), (f'/chrome/{sid}/js', 'GET')):
        assert (await call(path, method)).status_code == 404, path
    assert len(calls) == n
    # not configured -> clear message, no call
    A2, calls2 = make_A(configured=False)
    r = await RAG.api(A2, Req(), '/api/ra/chrome', 'GET', 'noreply@palverse.io', 'palverse', 'owner')
    assert r.status_code == 503 and not calls2
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        json.dump({'url': 'http://127.0.0.1:18795', 'token': 'local'}, open(os.path.join(d, 'remote-agents.json'), 'w'))
        A2.SEC = d
        assert RAG.config(A2) == {'url': 'http://127.0.0.1:18795', 'token': 'local'}
        cfgs = []
        A2._sbx = lambda m, p, b, raw, cfg, label, t: (cfgs.append(cfg), (200, {'ok': True}, None))[1]
        assert (await RAG.api(A2, Req(), '/api/ra/chrome', 'GET', 'noreply@palverse.io', 'palverse', 'owner')).status_code == 200
        assert cfgs[-1]['token'] == 'local'
        Path(d, 'brain-agents.json').write_text(json.dumps({'url': 'http://127.0.0.1:18796', 'token': 'brains'}))
        await RAG.remote(A2, 'GET', '/brain-turns/' + sid)
        assert cfgs[-1]['token'] == 'brains'
        await RAG.remote(A2, 'GET', '/status')
        assert cfgs[-1]['token'] == 'local'
    print('remote_agents_test ok')


async def chats():
    """Codex agents' chats: listed from Palverse's own chat history (no sessions on the agent host), read-only."""
    from mongomock_motor import AsyncMongoMockClient
    from bson import ObjectId
    A, _ = make_A(); A.db = AsyncMongoMockClient()['t']
    A.BOTS = [{'id': 'cat', 'staffList': [{'name': 'Ms Cat'}]}, {'id': 'alex', 'staffList': [{'name': 'Alex'}]}]
    await A.db.staff_brains.insert_many([{'id': 'brain_c', 'type': 'codex', 'name': 'Condex'}, {'id': 'brain_k', 'type': 'claude_code', 'name': 'Max'}])
    await A.db.staff_wiring.insert_many([{'id': 'w1', 'tenant_id': 't1', 'staff': 'cat', 'brain': {'ref': 'brain_c'}},
                                         {'id': 'w2', 'tenant_id': 't1', 'staff': 'alex', 'brain': {'ref': 'brain_k'}}])
    await A.db.tenants.insert_one({'id': 't1', 'name': 'Palverse Demo'})
    c1 = ObjectId(); await A.db.staff_convos.insert_many([
        {'_id': c1, 'wid': 'w1', 'chat_id': '5', 'title': 'Công', 'last_at': 1_800_000_000_000, 'state': {'x': 1},
         'log': [{'r': 'user', 'by': 'Công', 't': 'hi', 'ts': 1_800_000_000_000}, {'r': 'assistant', 't': 'Hello!', 'ts': 1_800_000_000_500}]},
        {'wid': 'w2', 'chat_id': '6', 'last_at': 1_800_000_000_000, 'log': []}])  # a Claude Code agent: its sessions come from the agent host
    call = lambda path, query=None, email='noreply@palverse.io': RAG.api(A, Req(None, query), '/api/ra' + path, 'GET', email, 't1', 'owner')
    rows = json.loads((await call('/chats')).body)['chats']
    assert [(r['id'], r['agent_name'], r['brain_name'], r['tenant_name'], r['turns'], r['kind']) for r in rows] == [('chat_' + str(c1), 'Ms Cat', 'Condex', 'Palverse Demo', 1, 'chat')], rows
    assert json.loads((await call('/chats', {'since': '1900000000'})).body)['chats'] == []  # the date filter
    d = json.loads((await call('/chats/chat_' + str(c1))).body)
    assert [(m['role'], m['text']) for m in d['messages']] == [('user', 'hi'), ('assistant', 'Hello!')] and d['chat']['tenant_name'] == 'Palverse Demo'
    assert (await call('/chats/chat_' + 'f' * 24)).status_code == 404 and (await call('/chats', email='x@y.z')).status_code == 403
    print('codex chats ok')

asyncio.run(main())
asyncio.run(chats())
