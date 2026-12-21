"""Brain Pool sharing (staff_wiring.share_brain): a person who is owner/admin of several workspaces shares a brain from one
with the others; only those workspaces, only from the workspace that owns it; unsharing takes it from the agents there.
In-memory Mongo. Run: PV_SRV=api-py python api-py/tests/brain_share_test.py"""
import asyncio, json, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import staff_wiring as SW

B = 'brain_' + 'a' * 32


class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()


class Req:
    def __init__(s, data=None): s.data = data


async def main():
    async def jbody(req, lim=8192): return req.data
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=Resp, jbody=jbody)
    db = A.db
    await db.system_settings.insert_one({'_id': 'limits', 'cloud_brains': 20})  # this test adds many brains to one workspace (System Settings)
    await db.tenants.insert_many([{'id': t, 'name': n} for t, n in (('t1', 'Northwind'), ('t2', 'Fabrikam'), ('t3', 'Stranger'), ('t4', 'Member only'))])
    await db.memberships.insert_many([
        {'tenant_id': 't1', 'email': 'ada@x.io', 'role': 'owner', 'status': 'active'},
        {'tenant_id': 't2', 'email': 'ada@x.io', 'role': 'admin', 'status': 'active'},
        {'tenant_id': 't4', 'email': 'ada@x.io', 'role': 'member', 'status': 'active'},
        {'tenant_id': 't3', 'email': 'zoe@x.io', 'role': 'owner', 'status': 'active'}])
    await SW.P(A).insert_one({'id': B, 'tenant_id': 't1', 'name': 'Claude Max', 'type': 'claude_code'})

    ws = json.loads((await SW.pool_api(A, Req(), SW.POOL + '/workspaces', 'GET', 't1', email='ada@x.io')).body)['workspaces']
    assert ws == [{'id': 't2', 'name': 'Fabrikam'}], ws  # owner/admin elsewhere only, not this one, not member-only

    share = lambda T, who, w: SW.pool_api(A, Req({'workspaces': w}), f'{SW.POOL}/{B}/share', 'PUT', T, email=who)
    try: await share('t1', 'ada@x.io', ['t3']); raise AssertionError('shared with a stranger workspace')
    except SW.WiringError as e: assert e.code == 403
    try: await share('t2', 'ada@x.io', ['t1']); raise AssertionError('shared from a workspace that does not own it')
    except SW.WiringError as e: assert e.code == 404
    j = json.loads((await share('t1', 'ada@x.io', ['t2'])).body)
    assert j['shared_with'] == ['t2'] and j['unassigned'] == 0
    assert (await SW.P(A).find_one({'id': B}))['shared_with'] == ['t2']

    # a brain in use cannot be deleted: the message names this workspace's agents and counts those elsewhere; nothing is removed
    A.BOTS = [{'id': 'alex', 'name': 'Alex'}]
    await SW.W(A).insert_many([{'id': 'd1', 'tenant_id': 't1', 'staff': 'alex', 'brain': {'ref': B}}, {'id': 'd2', 'tenant_id': 't2', 'staff': 'mia', 'brain': {'ref': B}}])
    try: await SW.pool_api(A, Req(), f'{SW.POOL}/{B}', 'DELETE', 't1', email='ada@x.io'); raise AssertionError('deleted a brain in use')
    except SW.WiringError as e: assert e.code == 409 and str(e) == 'This brain is in use. Detach it first from: Alex, 1 agent in other workspaces.', e
    assert await SW.P(A).find_one({'id': B})
    # the listing names who would lose it (this workspace first, then others with their workspace) for Delete to confirm
    A.OWNER_EMAIL, A.ORIGINS, A.BOT_T, A.tbots = 'captain@x.io', ['https://palverse.io'], {'alex': 't1', 'mia': 't2'}, lambda T: [b for b in A.BOTS if A.BOT_T.get(b['id']) == T]
    meta = json.loads((await SW.settings(A, Req(), SW.BASE, 'GET', 'ada@x.io', 't1', 'owner')).body)
    assert next(b for b in meta['pool'] if b['id'] == B)['used_by'] == [{'name': 'Alex'}, {'name': 'mia', 'workspace': 'Fabrikam'}], meta['pool']
    # confirmed (detach: true): every agent using it is left without a brain, then it is deleted
    B2 = 'brain_' + 'c' * 32
    await SW.P(A).insert_one({'id': B2, 'tenant_id': 't1', 'name': 'Spare', 'type': 'claude_code'})
    await SW.W(A).update_many({'id': {'$in': ['d1', 'd2']}}, {'$set': {'brain': {'ref': B2}}})
    j = json.loads((await SW.pool_api(A, Req({'detach': True}), f'{SW.POOL}/{B2}', 'DELETE', 't1', email='ada@x.io')).body)
    assert j == {'ok': True, 'detached': 2}, j
    assert not await SW.P(A).find_one({'id': B2}) and await SW.W(A).count_documents({'brain.ref': B2}) == 0
    await SW.W(A).delete_many({'id': {'$in': ['d1', 'd2']}})

    A.ORIGINS, A.OWNER_EMAIL = ['https://palverse.io'], 'captain@x.io'
    # Edit brain: name and model, each optional; the revision stays, so chats keep their conversation
    put = lambda o: SW.pool_api(A, Req(o), f'{SW.POOL}/{B}', 'PUT', 't1', email='ada@x.io')
    await SW.P(A).update_one({'id': B}, {'$set': {'revision': 'r1'}})
    assert json.loads((await put({'name': ' Max ', 'model': 'opus'})).body)['model'] == 'opus'
    await put({'name': 'Claude Max'}); d = await SW.P(A).find_one({'id': B}); assert (d['name'], d['model'], d['revision']) == ('Claude Max', 'opus', 'r1'), d
    await put({'model': ''}); assert (await SW.P(A).find_one({'id': B}))['model'] == ''
    for bad in ({'model': 'gpt'}, {'model': 5}, {'name': ''}):
        try: await put(bad); raise AssertionError(bad)
        except SW.WiringError as e: assert e.code == 400

    # API keys and credentials JSON: the platform admin only; a workspace owner/admin signs in in the browser
    A.enc_key, A.dec_key = lambda v: 'enc:' + v, lambda v: v[4:]
    async def catalog(*a, **k): return {'permissions': [], 'skills': []}
    SW.skills_catalog = catalog
    ran = []
    class Ok:
        async def run(self, A, ctx): ran.append(ctx['wire']['brain']['auth']); return 'OK'
        def __getattr__(self, n): return getattr(real, n)
    real = SW.BRAINS['claude_code']; SW.BRAINS['claude_code'] = Ok()
    add = lambda o, boss=False: SW.pool_api(A, Req({'name': 'N', 'type': 'claude_code', **o}), SW.POOL, 'POST', 't1', boss, email='ada@x.io')
    check = lambda i, o, boss=False: SW.pool_api(A, Req(o), f'{SW.POOL}/{i}/verify', 'POST', 't1', boss, email='ada@x.io')
    async def refused(c):
        try: await c
        except SW.WiringError as e: assert e.code == 403 and 'browser' in str(e), e
        else: raise AssertionError('a non-admin used a key or JSON')
    for o in ({'auth': 'token', 'token': 'k-1'}, {'auth': 'credentials_file'}, {'token': 'k-1'}): await refused(add(o))
    assert json.loads((await add({'auth': 'login'})).body)['auth'] == 'login' and json.loads((await add({})).body)['auth'] == 'login'
    key = json.loads((await add({'auth': 'token', 'token': 'k-1'}, True)).body)['id']  # the admin may
    for o in ({'auth': 'token', 'token': 'k-2'}, {'token': 'k-2'}, {'auth': 'credentials_file', 'credential': '{}'}, {'credential': '{}'}): await refused(check(key, o))
    assert not ran and (await SW.P(A).find_one({'id': key}))['token_enc'] == 'enc:k-1'
    assert json.loads((await check(key, {})).body)['status'] == 'working' and ran == ['token']  # a brain that already uses a key still works and can be checked
    SW.BRAINS['claude_code'] = real; await SW.P(A).delete_many({'id': {'$ne': B}})

    # the list says which computer a local brain runs on
    await db.devices.insert_one({'id': 'dv_1', 'tenant_id': 't1', 'name': 'Studio Mac'})
    await SW.P(A).insert_one({'id': 'brain_local', 'tenant_id': 't1', 'name': 'Home', 'type': 'claude_code', 'local_device': 'dv_1', 'local_active': True, 'created': 1})
    A.tbots = lambda T: []; A.BOT_T = {}
    r = await SW.api(A, Req(), SW.BASE, 'GET', 'ada@x.io', 't1', 'owner')
    pool = {x['id']: x for x in json.loads(r.body)['pool']}; assert json.loads(r.body)['auth_methods'] == ['login']
    assert pool['brain_local']['computer'] == 'Studio Mac' and pool['brain_local']['local'] and 'computer' not in pool[B], pool
    await SW.P(A).delete_one({'id': 'brain_local'})

    # an agent in t2 uses it; unsharing takes it away there and resets that chat's session
    await SW.W(A).insert_one({'id': 'sw_t2', 'tenant_id': 't2', 'staff': 'mia', 'brain': {'ref': B, 'tools': []}})
    await SW.C(A).insert_one({'wid': 'sw_t2', 'chat_id': '1', 'state': {'session': 's1'}})
    j = json.loads((await share('t1', 'ada@x.io', [])).body)
    assert j == {'id': B, 'shared_with': [], 'unassigned': 1}
    assert (await SW.W(A).find_one({'id': 'sw_t2'}))['brain'] == {} and (await SW.C(A).find_one({'wid': 'sw_t2'}))['state'] == {'reset': "the agent's brain was removed"}  # its next reply says so

    # a workspace the person is no longer admin of keeps the brain (they cannot see it to untick it)
    await SW.P(A).update_one({'id': B}, {'$set': {'shared_with': ['t3']}})
    j = json.loads((await share('t1', 'ada@x.io', ['t2'])).body)
    assert j['shared_with'] == ['t2', 't3']
    print('brain_share_test ok')

asyncio.run(main())
