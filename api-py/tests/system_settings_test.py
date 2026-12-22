"""Platform console → System Settings (system_settings.api): the platform owner sets the most Cloud Brains and Local Brains a
workspace may have; resource_limits checks and the Usage panel use them. In-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/system_settings_test.py"""
import asyncio, json, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import resource_limits as RL, system_settings as SS


async def main():
    body = {}
    async def jbody(req, lim=8192): return body['v']
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], now_ms=lambda: 1_800_000_000_000, jbody=jbody,
                              J=lambda code, o: (code, json.loads(json.dumps(o))))
    db = A.db
    assert await SS.api(A, None, '/api/admin/other', 'GET', 'o@x') is None and await SS.api(A, None, '/api/admin/settings', 'POST', 'o@x') is None

    # never saved: the defaults
    code, r = await SS.api(A, None, '/api/admin/settings', 'GET', 'o@x')
    assert code == 200 and r['limits']['cloud_brains'] == {'name': 'Cloud Brains', 'value': 1, 'default': 1, 'min': 0, 'max': SS.MAX}, r
    assert r['limits']['local_brains']['value'] == 3 and r['updated'] is None and list(r['limits']) == ['cloud_brains', 'local_brains']
    assert await SS.github_repo_mb(A) == 100

    await db.staff_brains.insert_many([{'id': 'brain_c1', 'tenant_id': 't1', 'type': 'claude_code'},
                                       {'id': 'brain_c2', 'tenant_id': 't2', 'type': 'codex'}])
    try: await RL.check(A, 't1', 'cloud_brains'); raise AssertionError('a second Cloud Brain with the default limit')
    except RL.LimitError as e: assert 'can have 1 Cloud Brain.' in str(e) and 'the one you have' in str(e), e

    # invalid values are refused and nothing is saved
    for bad in ({'limits': {'cloud_brains': -1}}, {'limits': {'cloud_brains': SS.MAX + 1}}, {'limits': {'cloud_brains': 2.5}},
                {'limits': {'cloud_brains': True}}, {'limits': {'cloud_brains': '3'}}, {'limits': {'disk': 5}}, {'limits': {}}, [], {'x': 1},
                {'limits': {'github_repo_mb': 0}}, {'limits': {'github_repo_mb': SS.REPO_MB_MAX + 1}}, {'limits': {'github_repo_mb': 1.5}},
                {'limits': {'disk_mb': -1}}, {'limits': {'computers': SS.MAX + 1}}):  # the last five: unknown in the public edition
        body['v'] = bad
        code, r = await SS.api(A, None, '/api/admin/settings', 'PUT', 'o@x')
        assert code == 400 and r['error'], (bad, r)
    assert await db.system_settings.count_documents({}) == 0

    # 3 Cloud Brains a workspace: a second and third may be added, a fourth may not
    body['v'] = {'limits': {'cloud_brains': 3}}
    code, r = await SS.api(A, None, '/api/admin/settings', 'PUT', 'o@x')
    assert code == 200 and r['limits']['cloud_brains']['value'] == 3 and r['limits']['local_brains']['value'] == 3 and r['by'] == 'o@x', r
    await RL.check(A, 't1', 'cloud_brains', 2)
    try: await RL.check(A, 't1', 'cloud_brains', 3); raise AssertionError('past 3 Cloud Brains')
    except RL.LimitError as e: assert 'can have 3 Cloud Brains. Remove one first' in str(e), e
    assert (await RL.usage(A, 't1'))['limits'] == {'disk': 1024 ** 3, 'cloud_brains': 3, 'local_brains': 3, 'computers': 3}

    # saving one setting keeps the other; 0 turns new brains of that kind off
    body['v'] = {'limits': {'local_brains': 0}}
    code, r = await SS.api(A, None, '/api/admin/settings', 'PUT', 'o@x')
    assert code == 200 and r['limits']['cloud_brains']['value'] == 3 and r['limits']['local_brains']['value'] == 0
    try: await RL.check(A, 't1', 'local_brains'); raise AssertionError('Local Brains are off')
    except RL.LimitError as e: assert 'turned off' in str(e)


    # lowering below what a workspace has removes nothing; only adding is refused
    body['v'] = {'limits': {'cloud_brains': 0}}
    await SS.api(A, None, '/api/admin/settings', 'PUT', 'o@x')
    assert await db.staff_brains.count_documents({}) == 2
    try: await RL.check(A, 't3', 'cloud_brains'); raise AssertionError('Cloud Brains are off')
    except RL.LimitError as e: assert 'Cloud Brains are turned off' in str(e)
    print('system_settings_test ok')


asyncio.run(main())
