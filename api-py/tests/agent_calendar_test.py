"""Agents' calendar events (agent_calendar.py): the agent's API through automations.api, isolation, and the owner's calendar.
Also runs the skill's auto.py against it. Run: PV_SRV=api-py python api-py/tests/agent_calendar_test.py"""
import asyncio, datetime, importlib.util, io, json, os, sys, types, contextlib, urllib.parse; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import automations as AU, agent_calendar as CAL

class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()
class Req:
    def __init__(s, o=None, q=None): s.o, s.query_params = o, q or {}
async def jbody(req, lim=8192): return req.o
HCM, DAY = 'Asia/Ho_Chi_Minh', 86400000
def utc(*a): return int(datetime.datetime(*a, tzinfo=datetime.timezone.utc).timestamp() * 1000)

async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=lambda c, o: Resp(c, o), jbody=jbody)
    await AU.ensure_indexes(A)
    max_ = {'tenant_id': 't1', 'staff': 'max', 'chat': {'by': 'Sam', 'role': 'owner'}}; leo = {**max_, 'staff': 'leo', 'chat': {'role': 'automation'}}; eve = {**max_, 'tenant_id': 't2', 'staff': 'eve'}
    async def call(method, p='', o=None, tok=max_, q=None):
        r = await AU.api(A, Req(o, q), '/api/agent/automations/calendar' + p, method, tok); return r.status_code, json.loads(r.body)
    c, r = await call('POST', '', {'title': 'Launch', 'start': '2026-12-24', 'end': '2026-12-26', 'labels': ['Launch', '#launch', ' '], 'notes': 'v2\nsite'}); assert c == 201, r
    ev = r['event']; assert ev['all_day'] and ev['labels'] == ['Launch'] and ev['end'] == '2026-12-26' and ev['notes'] == 'v2\nsite' and ev['created_by'] == 'Sam · owner', ev
    c, r = await call('POST', '', {'title': 'Post', 'start': '2026-12-24 09:00', 'tz': HCM, 'labels': ['LAUNCH', 'Content']}, leo); assert c == 201 and r['event']['labels'] == ['Launch', 'Content'], r
    post = r['event']['id']; assert (await CAL.coll(A).find_one({'id': post}))['start'] == utc(2026, 12, 24, 2)
    await call('POST', '', {'title': 'Secret', 'start': '2026-12-24', 'labels': ['Hidden']}, eve)
    for bad in ({'title': ''}, {'start': 'tomorrow'}, {'start': '2026-02-30'}, {'start': '2026-12-24 09:00', 'tz': None}, {'start': '2026-12-24 09:00', 'tz': 'Mars/Base'}, {'end': '2026-12-01'}, {'end': '2027-12-24'},
                {'labels': 'x'}, {'labels': list('abcdef')}, {'labels': ['x' * 31]}, {'notes': 'x' * 2001}, {'start': '9999-12-31'}, {'start': '2026-12-24 09:00', 'tz': HCM, 'end': '2026-12-25'}):
        c, r = await call('POST', '', {'title': 'T', 'start': '2026-12-24', **bad}); assert c == 400 and r['error'], (bad, r)
    # an agent sees and changes only its own
    c, r = await call('GET', '', None, max_, {'from': '2026-12-26', 'to': '2026-12-31'}); assert [e['id'] for e in r['events']] == [ev['id']] and r['labels_in_use'] == ['Content', 'Launch'], r
    c, r = await call('GET', '', None, max_, {'from': '2026-12-27'}); assert r['events'] == [], r
    for m, o in (('GET', None), ('PUT', {'title': 'x'}), ('DELETE', None)): assert (await call(m, '/' + post, o))[0] == 404
    assert (await call('GET', '', None, max_, {'from': 'x'}))[0] == 400 and (await call('GET', '/nope'))[0] == 404 and (await call('DELETE'))[0] == 405
    c, r = await call('PUT', '/' + ev['id'], {'start': '2026-12-25'}); assert c == 400 and 'end' in r['error']
    c, r = await call('PUT', '/' + ev['id'], {'start': '2026-12-25', 'end': ''}); assert c == 200 and r['event']['start'] == '2026-12-25' and 'end' not in r['event'] and r['event']['labels'] == ['Launch'], r
    c, r = await call('PUT', '/' + ev['id'], {'labels': []}); assert r['event']['labels'] == [] and r['event']['title'] == 'Launch'
    assert (await call('PUT', '/' + ev['id'], {}))[0] == 400
    # the owner's calendar: both agents, this workspace only; a removed agent's event too; ranges
    async def cal(a, b): r = await AU.calendar(A, 't1', {'max': {'name': 'Max', 'color': ''}}, a, b); return json.loads(r.body)
    r = await cal(utc(2026, 12, 1), utc(2026, 12, 31)); assert [(e['staff'], e['title']) for e in r['events']] == [('leo', 'Post'), ('max', 'Launch')] and r['labels'] == ['Content', 'Launch'], r
    assert (await cal(utc(2027, 1, 1), utc(2027, 1, 31)))['events'] == []
    assert (await CAL.owner_delete(A, 't2', post)).status_code == 404 and (await CAL.owner_delete(A, 't1', post)).status_code == 200
    CAL.MAX_PER_AGENT = 1; assert (await call('POST', '', {'title': 'T', 'start': '2026-12-24'}))[0] == 429; CAL.MAX_PER_AGENT = 1000
    # the skill's commands
    spec = importlib.util.spec_from_file_location('auto', os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../skills/automations/auto.py')); auto = importlib.util.module_from_spec(spec); spec.loader.exec_module(auto)
    calls = []
    def fake(method, path='', body=None, root=''): calls.append((method, path, body)); return {'event': {}, 'events': []}
    auto.api = fake
    for argv in (['event-add', '--title', 'Demo', '--start', '2026-12-30 10:00', '--tz', HCM, '--label', 'Content', '--label', 'Demo'], ['event-edit', ev['id'], '--end', '', '--label', ''], ['event-list', '--from', '2026-12-01'], ['event-delete', ev['id']]):
        sys.argv = ['auto.py', *argv]
        with contextlib.redirect_stdout(io.StringIO()): auto.main()
    assert calls[2][1] == '/calendar?from=2026-12-01' and [x[0] for x in calls] == ['POST', 'PUT', 'GET', 'DELETE'], calls
    for (m, path, body), want in zip((calls[0], calls[1], calls[3]), (201, 200, 200)):
        c, r = await call(m, path.removeprefix('/calendar'), body); assert c == want, r
    print('agent_calendar_test ok')

asyncio.run(main())
