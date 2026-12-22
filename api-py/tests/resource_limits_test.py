"""Workspace resource limits (resource_limits.py): disk sums public files, stored media, issue files and the agent host's
agent workspaces (cached, kept when the host is away); Cloud Brains, Local Brains (only on paired computers) and Computers
are counted; past a limit adding is refused (pairing codes, a 4th local brain is not registered). In-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/resource_limits_test.py"""
import asyncio, json, os, sys, tempfile, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
os.environ['PV_FILES_DIR'] = tempfile.mkdtemp()
from mongomock_motor import AsyncMongoMockClient
import blobstore as BS, resource_limits as RL, remote_agents as RAG, devices as DV

BS.ROOT = __import__('pathlib').Path(os.environ['PV_FILES_DIR'])


class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()


host = {'bytes': 300 * 1024 ** 2, 'up': True}


async def remote(A, method, path, body=None, timeout=60):
    assert method == 'GET' and path == '/tenant/t1/usage'
    return (200, {'bytes': host['bytes']}) if host['up'] else (503, {'error': 'unreachable'})


async def main():
    RAG.remote = remote
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=Resp, BASE='https://palverse.io')
    db = A.db
    await db.agent_files.insert_many([{'tenant_id': 't1', 'size': 100 * 1024 ** 2}, {'tenant_id': 't2', 'size': 900 * 1024 ** 2}])
    await db.vm_images.insert_one({'tenant_id': 't1', 'id': 'vi_' + 'a' * 16, 'file': await BS.put('vm_images', 'vi_' + 'a' * 16, b'x' * 5000, 'jpg')})
    await db.vm_audio.insert_one({'tenant_id': 't1', 'id': 'va_' + 'b' * 16, 'file': 'vm_audio/bb/va_' + 'b' * 16 + '.mp3'})  # file already gone: 0
    await db.vm_render.insert_one({'tenant_id': 't1', 'id': 'vr_1'})
    await db['vm_video.files'].insert_many([{'metadata': {'render': 'vr_1'}, 'length': 7000}, {'metadata': {'render': 'vr_other'}, 'length': 10 ** 9}])
    await db['issue_images.files'].insert_one({'metadata': {'tenant_id': 't1'}, 'length': 300})

    d = await RL.disk(A, 't1')
    assert d['parts'] == {'agents': 300 * 1024 ** 2, 'public_files': 100 * 1024 ** 2, 'media': 12000, 'issues': 300} and not d['partial'], d
    host['bytes'] = 1
    assert (await RL.disk(A, 't1'))['parts']['agents'] == 300 * 1024 ** 2  # cached for a minute
    host['up'] = False
    d = await RL.disk(A, 't1', fresh=True)
    assert d['partial'] and d['parts']['agents'] == 300 * 1024 ** 2  # the host is away: its last value is kept
    host.update(up=True, bytes=950 * 1024 ** 2); RL.forget('t1')
    r = await RL.block(A, 't1', 'disk')
    assert r.status_code == 507 and 'of its 1.00 GB of storage' in json.loads(r.body)['error'], r.body  # 950 MB + 100 MB + media
    host['bytes'] = 0; RL.forget('t1')
    assert await RL.block(A, 't1', 'disk', 500 * 1024 ** 2) is None and (await RL.block(A, 't1', 'disk', 950 * 1024 ** 2)).status_code == 507

    # brains and computers
    await db.staff_brains.insert_many([{'id': 'brain_c1', 'tenant_id': 't1', 'type': 'claude_code'},
                                       {'id': 'brain_l1', 'tenant_id': 't1', 'local_device': 'dv_1'},
                                       {'id': 'brain_l2', 'tenant_id': 't1', 'local_device': 'dv_gone'},  # its computer was removed
                                       {'id': 'brain_x', 'tenant_id': 't2', 'type': 'codex'}])
    await db.devices.insert_many([{'id': 'dv_1', 'tenant_id': 't1'}, {'id': 'dv_2', 'tenant_id': 't1'}])
    assert await RL.counts(A, 't1') == {'cloud_brains': 1, 'local_brains': 1, 'brains': 2, 'computers': 2}  # brains: every kind (a free workspace's limit)
    try: await RL.check(A, 't1', 'cloud_brains'); raise AssertionError('a second Cloud Brain')
    except RL.LimitError as e: assert 'can have 1 Cloud Brain' in str(e)
    await RL.check(A, 't3', 'cloud_brains')  # another workspace is not affected

    u = await RL.usage(A, 't1')
    assert u['limits'] == {'disk': 1024 ** 3, 'cloud_brains': 1, 'local_brains': 3, 'computers': 3} and u['usage']['computers'] == 2 and u['names']['local_brains'].startswith('Local Brains')

    # a third computer may pair; a fourth pairing code is refused
    r = await DV.owner_api(A, '/computers', 'POST', {}, 't1', None, 'ada@x')
    assert r.status_code == 201, r.body
    await db.devices.insert_one({'id': 'dv_3', 'tenant_id': 't1'})
    r = await DV.owner_api(A, '/computers', 'POST', {}, 't1', None, 'ada@x')
    assert r.status_code == 409 and 'can have 3 computers' in json.loads(r.body)['error']

    # the platform admin's workspaces (app.plan_exempt) pair any number of computers
    async def plan_exempt(T): return T == 't1'
    A.plan_exempt = plan_exempt
    r = await DV.owner_api(A, '/computers', 'POST', {}, 't1', None, 'ada@x')
    assert r.status_code == 201, r.body
    u = await RL.usage(A, 't1'); assert u['limits']['computers'] is None and u['usage']['computers'] == 3, u
    del A.plan_exempt

    # Palverse Agent registers local brains: past 3 in the workspace a new one is not registered
    await db.staff_brains.insert_one({'id': 'brain_l3', 'tenant_id': 't1', 'local_device': 'dv_2'})
    d2 = await db.devices.find_one({'id': 'dv_2'}, {'_id': 0})
    new = lambda i: {'id': i, 'type': 'claude_code', 'name': 'Mac ' + i[-2:]}
    upd = {'service': 'desktop'}
    await DV.register_local(A, d2, {'local_brains': [new('brain_' + 'a' * 32)]}, upd)
    assert upd['local_brains'] == ['brain_' + 'a' * 32] and (await RL.counts(A, 't1'))['local_brains'] == 3
    upd = {'service': 'desktop'}
    await DV.register_local(A, d2, {'local_brains': [new('brain_' + 'a' * 32), new('brain_' + 'b' * 32)]}, upd)
    assert upd['local_brains'] == ['brain_' + 'a' * 32] and not await db.staff_brains.find_one({'id': 'brain_' + 'b' * 32}), upd  # the 4th is skipped
    print('resource_limits_test ok')


asyncio.run(main())
