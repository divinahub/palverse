"""The second brain's first API (agent_brain.py): personal vs company brains, the default brain, isolation, limits, search. Run: PV_SRV=api-py python api-py/tests/agent_brain_test.py"""
import asyncio, json, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import agent_brain as BR

class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()
class Req:
    def __init__(s, o=None, q=None): s.o, s.query_params = o, q or {}
async def jbody(req, lim=8192): return req.o

async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=lambda c, o: Resp(c, o), jbody=jbody,
                              BOTS=[{'id': 'max', 'staffList': [{'name': 'Max'}]}, {'id': 'leo', 'name': 'Leo'}])
    await BR.ensure_indexes(A)
    max_ = {'tenant_id': 't1', 'staff': 'max', 'chat': {'by': 'Sam', 'role': 'owner'}}; leo = {**max_, 'staff': 'leo', 'chat': {}}
    eve = {**max_, 'tenant_id': 't2', 'staff': 'eve'}
    async def call(method, p='', o=None, tok=max_, q=None):
        r = await BR.api(A, Req(o, q), '/api/agent/brain' + p, method, tok); return r.status_code, json.loads(r.body)

    # personal by default; paths are normalised to .md
    c, r = await call('PUT', '/file', {'path': ' Clients / Acme ', 'text': '# Acme\r\nBig client'}); assert c == 201 and r['saved']['path'] == 'Clients/Acme.md' and r['saved']['brain'] == 'personal', r
    assert r['saved']['by'] == 'Max · for Sam', r
    c, r = await call('GET', '/file', q={'path': 'Clients/Acme'}); assert c == 200 and r['text'] == '# Acme\nBig client', r
    c, r = await call('GET', '/file', q={'path': 'Clients/Acme.md'}, tok=leo); assert c == 404, r            # another agent's personal brain
    c, r = await call('GET', '', tok=leo); assert r['files'] == [] and r['brain'] == 'personal' and r['default'] == 'personal', r
    # the company brain: shared by the workspace's agents, never another workspace's
    c, r = await call('PUT', '/file', {'brain': 'company', 'path': 'pricing.md', 'text': '# Pricing\nPro: $49'}, tok=leo); assert c == 201, r
    c, r = await call('PUT', '/file', {'brain': 'company', 'path': 'pricing', 'text': '- 2026-12-24: Pro is $59', 'mode': 'append'}); assert c == 200, r
    c, r = await call('GET', '/file', q={'brain': 'company', 'path': 'pricing.md'}, tok=leo); assert r['text'] == '# Pricing\nPro: $49\n- 2026-12-24: Pro is $59' and r['by'] == 'Max · for Sam', r
    assert (await call('GET', '/file', q={'brain': 'company', 'path': 'pricing.md'}, tok=eve))[0] == 404
    assert (await call('GET', '', q={'brain': 'company'}, tok=eve))[1]['files'] == []
    c, r = await call('PUT', '/file', {'brain': 'company', 'path': 'pricing.md', 'text': 'x', 'mode': 'create'}); assert c == 409, r
    # the default brain
    assert (await call('PUT', '/settings', {'default': 'team'}))[0] == 400
    c, r = await call('PUT', '/settings', {'default': 'company'}); assert r == {'default': 'company'}
    c, r = await call('GET', ''); assert r['brain'] == 'company' and [f['path'] for f in r['files']] == ['pricing.md'] and r['used']['files'] == 1, r
    assert (await call('GET', '/settings', tok=leo))[1] == {'default': 'personal'}
    c, r = await call('GET', '', q={'brain': 'personal'}); assert [f['path'] for f in r['files']] == ['Clients/Acme.md'], r
    # search: one brain, or both; case-insensitive, regex characters taken literally
    c, r = await call('GET', '/search', q={'q': 'pro is'}); assert [x['path'] for x in r['results']] == ['pricing.md'] and r['results'][0]['matches'][0]['line'] == 3, r
    c, r = await call('GET', '/search', q={'q': 'acme', 'brain': 'all'}); assert [(x['brain'], x['path']) for x in r['results']] == [('personal', 'Clients/Acme.md')], r
    assert (await call('GET', '/search', q={'q': '$49', 'brain': 'all'}, tok=leo))[1]['results'][0]['path'] == 'pricing.md'
    assert (await call('GET', '/search', q={'q': '.*'}))[1]['results'] == [] and (await call('GET', '/search', q={}))[0] == 400
    # move, delete
    c, r = await call('POST', '/move', {'brain': 'personal', 'from': 'Clients/Acme', 'to': 'clients/acme'}); assert c == 200 and r['moved']['to'] == 'clients/acme.md', r
    assert (await call('POST', '/move', {'brain': 'personal', 'from': 'nope', 'to': 'x'}))[0] == 404
    await call('PUT', '/file', {'brain': 'personal', 'path': 'b.md', 'text': 'b'})
    assert (await call('POST', '/move', {'brain': 'personal', 'from': 'b', 'to': 'clients/acme'}))[0] == 409
    c, r = await call('DELETE', '/file', q={'brain': 'personal', 'path': 'b'}); assert c == 200 and r['deleted'] == 'b.md'
    assert (await call('DELETE', '/file', q={'brain': 'personal', 'path': 'b'}))[0] == 404
    # bad input
    for bad in ('', '../x', 'a/../b', '.hidden', 'a/b/c/d/e.md', 'a\x00b', 'x' * 130, 'a/.git/b'):
        c, r = await call('PUT', '/file', {'path': bad, 'text': 'x'}); assert c == 400 and r['error'], (bad, r)
    assert (await call('PUT', '/file', {'brain': 'personal', 'path': 'Khách hàng/Ánh', 'text': 'ok'}))[0] == 201       # any script
    assert (await call('PUT', '/file', {'path': 'big', 'text': 'x' * (BR.FILE_MAX + 1)}))[0] == 400
    assert (await call('PUT', '/file', {'path': 'a', 'text': 'x', 'mode': 'merge'}))[0] == 400
    assert (await call('PUT', '/file', {'brain': 'team', 'path': 'a', 'text': 'x'}))[0] == 400
    assert (await call('GET', '/nope'))[0] == 404 and (await call('POST', ''))[0] == 405 and (await call('POST', '/file'))[0] == 405
    # limits per brain
    BR.BRAIN_FILES = 2
    c, r = await call('PUT', '/file', {'brain': 'company', 'path': 'two', 'text': 'x'}); assert c == 201
    c, r = await call('PUT', '/file', {'brain': 'company', 'path': 'three', 'text': 'x'}); assert c == 429, r
    assert (await call('PUT', '/file', {'brain': 'company', 'path': 'two', 'text': 'changed'}))[0] == 200   # replacing needs no room
    BR.BRAIN_FILES, BR.BRAIN_BYTES = 500, 30
    assert (await call('PUT', '/file', {'brain': 'company', 'path': 'two', 'text': 'y' * 40}))[0] == 429
    BR.BRAIN_BYTES = 10 * 1024 * 1024

    print('agent_brain_test ok')

asyncio.run(main())
