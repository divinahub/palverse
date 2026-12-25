"""Tools the agent host no longer offers are dropped from agents and pool brains (staff_wiring.sweep_tools), safely: only after a day
missing at every sweep, never when the host did not answer or answered with a partial list, and a workspace's own ws- skills only when
that workspace's list was read. Run: python api-py/tests/tools_sweep_test.py"""
import asyncio, importlib.util, sys, time, types
from pathlib import Path
from mongomock_motor import AsyncMongoMockClient
sys.path.insert(0, str(Path(__file__).parents[1]))
_spec = importlib.util.spec_from_file_location('staff_wiring_sweep', Path(__file__).parents[1] / 'staff_wiring.py')
SW = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(SW)

DAY = 24 * 3600


async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'])
    await SW.W(A).insert_many([
        {'tenant_id': 't1', 'staff': 'sam', 'brain': {'ref': 'b1', 'tools': ['email', 'drive', 'ws-notes']}},
        {'tenant_id': 't1', 'staff': 'roy', 'brain': {'ref': 'b1', 'tools': ['email']}},
        {'tenant_id': 't2', 'staff': 'eve', 'brain': {'ref': 'b2', 'tools': ['ws-crm', 'drive']}}])
    await SW.P(A).insert_one({'id': 'b1', 'tenant_id': 't1', 'name': 'Claude', 'tools': ['drive', 'shell']})
    host = {'up': True, 'skills': [{'id': 'email'}, {'id': 'images'}, {'id': 'buffer'}], 'ws': {'t1': ['ws-notes'], 't2': None}}

    async def system_skills(A, fresh=False):
        if host['up']: SW._skills.update(at=time.time(), data={'permissions': [{'id': 'shell'}], 'skills': host['skills']})
        else: SW._skills['at'] = time.time() - 3600  # the last good answer, an hour old
        return SW._skills['data']
    async def tenant_skills(A, T, fresh=False):
        ids = host['ws'].get(T)
        return {} if ids is None else {'skills': [{'id': i} for i in ids]}  # None: the workspace's list could not be read
    SW.system_skills, SW.tenant_skills = system_skills, tenant_skills
    async def of(staff): return (await SW.W(A).find_one({'staff': staff}))['brain']['tools']
    async def pool(): return (await SW.P(A).find_one({'id': 'b1'}))['tools']

    # a turn leaves a retired tool out at once, before the sweep forgets it: the host would refuse the whole message
    host['up'] = False; assert await SW.offered_tools(A, ['drive', 'email']) == ['drive', 'email']; host['up'] = True  # no list yet: nothing is judged
    assert await SW.offered_tools(A, ['drive', 'email', 'shell', 'ws-notes']) == ['email', 'shell', 'ws-notes']
    assert await SW.offered_tools(A, ['drive']) == [] and await of('sam') == ['email', 'drive', 'ws-notes']  # nothing saved

    t0 = 1_800_000_000
    assert await SW.sweep_tools(A, t0) == 0 and await of('sam') == ['email', 'drive', 'ws-notes']  # first seen missing: only noted
    assert (await SW.W(A).find_one({'staff': 'sam'}))['brain']['tools_missing'] == {'drive': t0}
    assert await SW.sweep_tools(A, t0 + DAY - 60) == 0 and await of('sam') == ['email', 'drive', 'ws-notes']  # not a day yet
    host['up'] = False
    assert await SW.sweep_tools(A, t0 + 2 * DAY) == 0 and await of('sam') == ['email', 'drive', 'ws-notes']  # the host did not answer now
    host.update(up=True, skills=[{'id': 'email'}])
    assert await SW.sweep_tools(A, t0 + 2 * DAY) == 0 and await of('sam') == ['email', 'drive', 'ws-notes']  # a partial list (1 of 4): nothing
    host['skills'] = [{'id': 'email'}, {'id': 'images'}, {'id': 'buffer'}]
    assert await SW.sweep_tools(A, t0 + DAY) == 3  # Sam's, Eve's and the pool brain's drive
    assert await of('sam') == ['email', 'ws-notes'] and await of('roy') == ['email'] and await pool() == ['shell']
    assert await of('eve') == ['ws-crm']  # t2's own skills could not be read: its ws- skill is not judged
    assert (await SW.W(A).find_one({'staff': 'sam'}))['brain']['tools_missing'] == {}
    # a skill that breaks for a while and comes back is forgiven
    host['skills'] = [{'id': 'images'}, {'id': 'buffer'}, {'id': 'x1'}]
    await SW.sweep_tools(A, t0 + 3 * DAY); assert (await SW.W(A).find_one({'staff': 'roy'}))['brain']['tools_missing'] == {'email': t0 + 3 * DAY}
    host['skills'] = [{'id': 'email'}, {'id': 'images'}, {'id': 'buffer'}]
    await SW.sweep_tools(A, t0 + 4 * DAY); assert await of('roy') == ['email'] and (await SW.W(A).find_one({'staff': 'roy'}))['brain']['tools_missing'] == {}
    # a workspace skill deleted from the workspace goes like any other, once its list was read
    host['ws']['t1'] = []
    await SW.sweep_tools(A, t0 + 5 * DAY); assert await of('sam') == ['email', 'ws-notes']
    assert await SW.sweep_tools(A, t0 + 6 * DAY + 1) == 1 and await of('sam') == ['email']
    assert SW.tools_missing(['a', 'b'], {'a'}, {'b': 0, 'c': 5}, 10) == (['a', 'b'], {'b': 0}, [])
    print('tools_sweep_test ok')


asyncio.run(main())
