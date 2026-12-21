"""Palverse Cloud free sign-ups (2026-12-21): a workspace with tenants.res_limits = resource_limits.FREE and
perms = tenant_admin.FREE_PERMS gets 100 MB storage, 1 brain in total, and no Chrome / Video Maker / Video Transcriber skills.
Other workspaces keep the defaults. In-memory Mongo. Run: PV_SRV=api-py python api-py/tests/free_cloud_test.py"""
import asyncio, json, os, sys, time, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import resource_limits as RL, staff_wiring as SW, tenant_admin as TADM


async def main():
    db = AsyncMongoMockClient()['t']
    async def exempt(T): return False
    A = types.SimpleNamespace(db=db, TEN=db.tenants, plan_exempt=exempt)
    await db.tenants.insert_many([{'id': 'free1', 'res_limits': dict(RL.FREE), 'perms': json.loads(json.dumps(TADM.FREE_PERMS))}, {'id': 'old'}])

    # limits: the free workspace's own on top of the defaults; others unchanged
    L = await RL.limits(A, 'free1'); assert L['disk'] == 100 * RL.MB and L['brains'] == 1 and L['cloud_brains'] == 1, L
    assert 'brains' not in await RL.limits(A, 'old') and (await RL.limits(A, 'old'))['disk'] == RL.GB

    # storage: 100 MB for the free workspace (the agent host is away in this test, so only stored files count)
    await db.agent_files.insert_one({'tenant_id': 'free1', 'size': 90 * RL.MB})
    await db.agent_files.insert_one({'tenant_id': 'old', 'size': 90 * RL.MB})
    try: await RL.check(A, 'free1', 'disk', 20 * RL.MB); raise AssertionError('free workspace went past 100 MB')
    except RL.LimitError as e: assert e.code == 507 and '100 MB' in str(e), e
    await RL.check(A, 'old', 'disk', 20 * RL.MB)  # 1 GB elsewhere

    # brains: one in total, whatever the kind (a Direct API brain counts too)
    await RL.check(A, 'free1', 'cloud_brains')
    await db.staff_brains.insert_one({'id': 'b1', 'tenant_id': 'free1', 'type': 'api'})
    for what in ('cloud_brains', 'local_brains', 'brains'):
        try: await RL.check(A, 'free1', what); raise AssertionError(what)
        except RL.LimitError as e: assert 'free Palverse Cloud plan has 1 brain' in str(e), e
    await db.staff_brains.insert_one({'id': 'b2', 'tenant_id': 'old', 'type': 'api'})
    await RL.check(A, 'old', 'cloud_brains')  # API brains do not count towards Cloud Brains elsewhere
    u = await RL.usage(A, 'free1'); assert u['usage']['brains'] == 1 and u['limits']['brains'] == 1 and 'brains' in u['names'], u
    assert 'brains' not in (await RL.usage(A, 'old'))['usage']

    # skills: Chrome and video ones are gone for the free workspace only
    ids = ['remote-chrome', 'browser', 'video-maker', 'images', 'speech', 'transcriber', 'email', 'automations']
    SW._skills.update(at=time.time(), data={'permissions': [], 'skills': [{'id': i} for i in ids], 'invalid': {}})
    for T in ('free1', 'old'): SW._tenant_skills[T] = (time.time(), {'skills': [{'id': 'ws-notes'}], 'invalid': {}})
    got = lambda c: [x['id'] for x in c['skills']]
    assert got(await SW.skills_catalog(A, tenant='free1')) == ['email', 'automations', 'ws-notes'], got(await SW.skills_catalog(A, tenant='free1'))
    assert got(await SW.skills_catalog(A, tenant='old')) == ids + ['ws-notes']
    assert not await TADM.allowed(A, 'free1', 'brains', 'chrome') and await TADM.allowed(A, 'old', 'brains', 'chrome')
    assert not await TADM.allowed(A, 'free1', 'hire', 'videomaker') and await TADM.allowed(A, 'free1', 'hire', 'sitebuilder')
    print('free_cloud_test ok')


asyncio.run(main())
