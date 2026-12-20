"""Agent automations (automations.py): cron engine, the agent's API rules and the scheduler's claim-and-fire.
In-memory Mongo (mongomock-motor), fake staff wiring. Run: PV_SRV=api-py python api-py/tests/automations_test.py"""
import asyncio, datetime, json, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from zoneinfo import ZoneInfo
from mongomock_motor import AsyncMongoMockClient
import automations as AU
_last = [0]
def _mono():  # a strictly increasing clock: runs started in the same millisecond (Windows timer) would otherwise have no order
    import time
    _last[0] = max(_last[0] + 1, int(time.time() * 1000)); return _last[0]
AU.now_ms = _mono

HCM = 'Asia/Ho_Chi_Minh'
def ms(s, tz=HCM): return int(datetime.datetime.fromisoformat(s).replace(tzinfo=ZoneInfo(tz)).timestamp() * 1000)
def local(m, tz=HCM): return datetime.datetime.fromtimestamp(m / 1000, ZoneInfo(tz)).strftime('%Y-%m-%d %H:%M %a')

class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()
class Req:
    def __init__(s, o=None): s.o = o
async def jbody(req, lim=8192): return req.o

def cron_tests():
    wed = ms('2026-12-02 10:00')  # a Wednesday
    assert local(AU.next_cron('0 9 * * 1-5', HCM, wed)) == '2026-12-03 09:00 Thu'
    assert local(AU.next_cron('30 8 * * mon', HCM, wed)) == '2026-12-07 08:30 Mon'
    assert local(AU.next_cron('0 10 1 * *', HCM, wed)) == '2027-01-01 10:00 Fri'
    assert local(AU.next_cron('0 8-20/2 * * *', HCM, wed)) == '2026-12-02 12:00 Wed'
    assert local(AU.next_cron('*/15 * * * *', HCM, ms('2026-12-02 10:07'))) == '2026-12-02 10:15 Wed'
    assert local(AU.next_cron('0 0 13 * 5', HCM, wed)) == '2026-12-04 00:00 Fri'  # day-of-month OR day-of-week
    assert local(AU.next_cron('0 9 * * 7', HCM, wed)) == '2026-12-06 09:00 Sun'
    assert AU.next_cron('0 9 29 2 *', HCM, wed) is None
    ny = 'America/New_York'  # DST: 9:00 local stays 9:00 local
    assert local(AU.next_cron('0 9 * * *', ny, ms('2027-03-13 12:00', ny)), ny) == '2027-03-14 09:00 Sun'
    for bad in ('0 9 * *', '61 * * * *', '0 25 * * *', 'x * * * *', '0 9 * * 8', '5-1 * * * *'):
        try: AU.parse_cron(bad); raise AssertionError(bad)
        except AU.AutoError: pass
    for bad, err in [({'cron': '*/5 * * * *', 'tz': HCM}, '15 minutes'), ({'cron': '0 9 * * *', 'tz': 'Mars/Base'}, 'timezone'),
                     ({'cron': '0 9 * * *', 'at': '2030-01-01 09:00', 'tz': HCM}, 'either'), ({'at': '2020-01-01 09:00', 'tz': HCM}, 'passed'),
                     ({'at': 'tomorrow', 'tz': HCM}, 'looks like')]:
        try: AU.schedule(bad); raise AssertionError(bad)
        except AU.AutoError as e: assert err in str(e), (bad, e)
    s, n = AU.schedule({'at': '2030-01-01 9:05', 'tz': HCM}); assert local(n) == '2030-01-01 09:05 Tue' and s['cron'] is None

def occurrence_tests():  # the calendar's times are exactly the ones the scheduler steps through, also over DST changes
    ny = 'America/New_York'
    for expr, tz, a, b in [('0 8,14,20 * * 1-5', HCM, '2026-12-02 10:00', '2027-01-10 00:00'), ('*/15 * * * *', HCM, '2026-12-02 10:07', '2026-12-04 00:00'),
                           ('0 0 13 * 5', HCM, '2026-12-01 00:00', '2027-01-14 00:00'), ('30 2 * * *', ny, '2027-03-12 00:00', '2027-03-17 00:00'),
                           ('*/30 1-3 * * *', ny, '2026-10-30 00:00', '2026-11-03 00:00')]:
        want, t, end = [], ms(a, tz), ms(b, tz)
        while (t := AU.next_cron(expr, tz, t)) and t < end: want.append(t)
        assert want and AU.occurrences(expr, tz, ms(a, tz), end, 10**6) == want, expr
    assert len(AU.occurrences('*/15 * * * *', HCM, ms('2026-12-02 10:07'), ms('2027-01-10 00:00'), 50)) == 50

async def calendar_tests(A):
    DAY, t0 = 86400000, ms('2026-12-14 00:00')
    base = {'tenant_id': 'cal', 'prompt': 'p', 'cron': None, 'at': None, 'tz': HCM, 'enabled': True, 'next_at': None}
    await AU.coll(A).insert_many([
        {**base, 'id': 'au_daily', 'staff': 'max', 'name': 'Daily', 'cron': '0 9 * * *', 'next_at': ms('2026-12-15 09:05'), 'created': 1},  # moved 5 min: the chat was busy
        {**base, 'id': 'au_once', 'staff': 'leo', 'name': 'Once', 'at': '2026-12-16 10:00', 'next_at': ms('2026-12-16 10:00'), 'created': 2},
        {**base, 'id': 'au_off', 'staff': 'leo', 'name': 'Paused', 'cron': '0 9 * * *', 'next_at': ms('2026-12-15 09:00'), 'enabled': False, 'created': 3},
        {**base, 'id': 'au_hook', 'staff': 'leo', 'name': 'Hook', 'trigger': 'webhook', 'hook': 'h', 'created': 4},
        {**base, 'id': 'au_other', 'tenant_id': 'other', 'staff': 'eve', 'name': 'Secret', 'cron': '0 9 * * *', 'next_at': ms('2026-12-15 09:00'), 'created': 5}])
    await AU.runs(A).insert_many([{'id': 'ar_1', 'auto': 'au_daily', 'tenant_id': 'cal', 'staff': 'max', 'trigger': 'scheduled', 'started': t0 + 9 * 3600000, 'finished': None, 'status': 'done', 'detail': 'x' * 400},
                                  {'id': 'ar_0', 'auto': 'au_daily', 'tenant_id': 'cal', 'staff': 'max', 'trigger': 'scheduled', 'started': t0 - DAY, 'finished': None, 'status': 'done', 'detail': ''},
                                  {'id': 'ar_2', 'auto': 'au_other', 'tenant_id': 'other', 'staff': 'eve', 'trigger': 'scheduled', 'started': t0 + 1, 'finished': None, 'status': 'done', 'detail': ''}])
    async def cal(a, b): r = await AU.calendar(A, 'cal', {'max': {'name': 'Max', 'color': '#fff'}}, a, b); return r.status_code, json.loads(r.body)
    c, r = await cal(str(t0), str(t0 + 4 * DAY)); x = {a['id']: a for a in r['automations']}
    assert c == 200 and list(x) == ['au_daily', 'au_once', 'au_off', 'au_hook'] and r['agents'] == [{'staff': 'max', 'name': 'Max', 'color': '#fff'}] and not r['truncated'], r
    assert [local(t)[:16] for t in x['au_daily']['times']] == ['2026-12-15 09:05', '2026-12-16 09:00', '2026-12-17 09:00'], x['au_daily']
    assert [h['id'] for h in x['au_daily']['runs']] == ['ar_1'] and len(x['au_daily']['runs'][0]['detail']) == 200
    assert x['au_once']['times'] == [ms('2026-12-16 10:00')] and x['au_off']['times'] == x['au_hook']['times'] == []
    c, r = await cal(t0 + 10 * DAY, t0 + 12 * DAY); assert [local(t)[:16] for t in r['automations'][0]['times']] == ['2026-12-24 09:00', '2026-12-25 09:00'], r  # a later month
    for bad in ((None, None), ('x', '5'), (t0, t0), (t0, t0 + 60 * DAY), (-5, 5)): assert (await cal(*bad))[0] == 400, bad
    old, AU.CAL_MAX = AU.CAL_MAX, 2
    c, r = await cal(t0, t0 + 4 * DAY); assert r['truncated'] and sum(len(a['times']) for a in r['automations']) == 2; AU.CAL_MAX = old
    await AU.coll(A).delete_many({}); await AU.runs(A).delete_many({})  # the scheduler tests below start empty

async def main():
    cron_tests(); occurrence_tests()
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=lambda c, o: Resp(c, o), jbody=jbody)
    await AU.ensure_indexes(A); await calendar_tests(A)
    owner = {'tenant_id': 't1', 'staff': 'max', 'chat': {'wid': 'w1', 'chat_id': '555', 'by': 'Sam', 'role': 'owner'}}
    member = {**owner, 'chat': {**owner['chat'], 'role': 'member'}}
    async def call(method, p='', o=None, tok=owner):
        r = await AU.api(A, Req(o), '/api/agent/automations' + p, method, tok); return r.status_code, json.loads(r.body)
    good = {'name': 'Weekly posts', 'prompt': 'Draft next week\'s posts and send them for approval.', 'cron': '0 9 * * mon', 'tz': HCM}
    c, r = await call('POST', '', good, member); assert c == 403 and 'owner or an admin' in r['error'], r
    c, r = await call('POST', '', good); assert c == 201 and r['automation']['next_run'].endswith('+07'), r
    aid = r['automation']['id']
    c, r = await call('GET'); assert c == 200 and [x['id'] for x in r['automations']] == [aid]
    c, r = await call('GET', '', None, member); assert c == 200  # anyone may list
    c, r = await call('GET', '', None, {**owner, 'staff': 'leo'}); assert r['automations'] == []  # another agent's are invisible
    c, r = await call('PUT', f'/{aid}', {'cron': '0 10 * * *'}); assert c == 200 and r['automation']['schedule'] == '0 10 * * *', r
    c, r = await call('PUT', f'/{aid}', {'enabled': False}); assert r['automation']['enabled'] is False and r['automation']['next_run'] is None
    c, r = await call('PUT', f'/{aid}', {'enabled': True}); assert r['automation']['enabled'] and r['automation']['next_run']
    c, r = await call('PUT', f'/{aid}', {'at': '2030-01-01 08:00'}); assert r['automation']['schedule'] == 'once at 2030-01-01 08:00', r
    c, r = await call('DELETE', f'/{aid}', None, member); assert c == 403
    c, r = await call('PUT', '/au_000000000000', {'name': 'x'}); assert c == 404
    c, r = await call('POST', '', {**good, 'name': ''}); assert c == 400 and 'name' in r['error']
    c, r = await call('POST', '', good, {**owner, 'chat': {'role': 'owner'}}); assert c == 400 and 'chat' in r['error']
    AU.MAX_PER_AGENT = 2; await call('POST', '', good); c, r = await call('POST', '', good); assert c == 429, r
    # scheduler: a due automation is claimed once and starts a turn in its chat with the automation role
    started = []
    SW = types.ModuleType('staff_wiring'); sys.modules['staff_wiring'] = SW
    SW.RUN_TIMEOUT, SW.RUNS, SW.RUN_CTX = 900, {}, {}
    SW.W = lambda A: A.db.staff_wiring; SW.C = lambda A: A.db.staff_convos
    SW.CHANNELS = {'telegram_bot': object()}; SW.BRAINS = {'claude_code': object()}
    SW.chat_wire = lambda w, chat: w; SW.channel_of = lambda w: SW.CHANNELS.get(((w or {}).get('channel') or {}).get('type'))  # Telegram chats here
    async def resolve_brain(A, w): return w
    async def context(A, wire, conv, msg): return {'text': msg.text, 'state': {}, 'role': 'owner'}
    async def work(A, wire, ch, br, ctx):
        started.append(ctx); ctx['outcome'] = ('failed', 'Claude Code failed.') if 'FAIL' in ctx['text'] else ('done', 'Here are the posts.')
    SW.resolve_brain, SW.context, SW.work = resolve_brain, context, work
    SW.Inbound = lambda chat, text, user, title, kind: types.SimpleNamespace(chat_id=chat, text=text, user=user)
    await A.db.staff_wiring.insert_one({'id': 'w1', 'tenant_id': 't1', 'staff': 'max', 'channel': {'type': 'telegram_bot'}, 'brain': {'type': 'claude_code'}})
    await A.db.staff_convos.insert_one({'wid': 'w1', 'chat_id': '555', 'user': {'id': 7}, 'busy': False})
    a = await A.db.agent_automations.find_one({'id': {'$ne': aid}})
    await A.db.agent_automations.update_one({'id': a['id']}, {'$set': {'next_at': AU.now_ms() - 1000}})
    await AU.tick(A); await asyncio.sleep(0)
    assert len(started) == 1 and started[0]['role'] == 'automation' and 'Weekly posts' in started[0]['text'], started
    for _ in range(3): await asyncio.sleep(0)
    d = await A.db.agent_automations.find_one({'id': a['id']}); assert d['next_at'] > AU.now_ms() and d['last_status'] == 'done' and d['runs'] == 1, d
    h = await A.db.agent_automation_runs.find_one({'auto': a['id']}); assert h['status'] == 'done' and h['trigger'] == 'scheduled' and h['detail'] == 'Here are the posts.', h
    await AU.tick(A); await asyncio.sleep(0); assert len(started) == 1  # not again
    # busy chat: wait and retry; run now; a removed chat pauses it
    await A.db.staff_convos.update_one({'chat_id': '555'}, {'$set': {'busy': True, 'last_at': AU.now_ms()}})
    await A.db.agent_automations.update_one({'id': a['id']}, {'$set': {'run_now': True}})
    await AU.tick(A); d = await A.db.agent_automations.find_one({'id': a['id']}); assert d['run_now'] and 'busy' in d['last_status'] and len(started) == 1
    await A.db.staff_convos.update_one({'chat_id': '555'}, {'$set': {'busy': False}})
    await AU.tick(A); await asyncio.sleep(0); d = await A.db.agent_automations.find_one({'id': a['id']})
    assert len(started) == 2 and 'run now' in started[1]['text'] and not d.get('run_now')
    await A.db.staff_convos.delete_many({}); await A.db.agent_automations.update_one({'id': a['id']}, {'$set': {'next_at': AU.now_ms() - 1}})
    await AU.tick(A); d = await A.db.agent_automations.find_one({'id': a['id']}); assert not d['enabled'] and 'no longer linked' in d['last_status']
    # a one-time automation switches itself off after its run
    await A.db.staff_convos.insert_one({'wid': 'w1', 'chat_id': '555', 'user': {'id': 7}, 'busy': False})
    await A.db.agent_automations.update_one({'id': aid}, {'$set': {'next_at': AU.now_ms() - 1, 'enabled': True}})
    await AU.tick(A); await asyncio.sleep(0); d = await A.db.agent_automations.find_one({'id': aid})
    assert not d['enabled'] and d['next_at'] is None and len(started) == 3
    # owner API: list with history, a failed run, re-run, pause, delete
    async def oc(method, sub, body=None):
        r = await AU.owner_api(A, sub, method, body or {}, 't1', 'max', 'owner@x.io'); return r.status_code, json.loads(r.body)
    await A.db.agent_automations.update_one({'id': a['id']}, {'$set': {'prompt': 'FAIL on purpose', 'enabled': True, 'next_at': AU.now_ms() - 1}})
    await AU.tick(A)
    for _ in range(3): await asyncio.sleep(0)
    c, r = await oc('GET', '/automations'); x = next(x for x in r['automations'] if x['id'] == a['id'])
    assert x['history'][0]['status'] == 'failed' and 'Claude Code failed' in x['history'][0]['detail'] and x['last_status'].startswith('failed'), x
    assert 'done' in [h['status'] for h in x['history']]  # runs started in the same millisecond have no fixed order
    c, r = await oc('POST', f"/automations/{a['id']}/run", {'rerun': True}); assert c == 200
    await A.db.agent_automations.update_one({'id': a['id']}, {'$set': {'prompt': 'now it works'}})
    await AU.tick(A)
    for _ in range(3): await asyncio.sleep(0)
    c, r = await oc('GET', '/automations'); x = next(x for x in r['automations'] if x['id'] == a['id'])
    assert x['history'][0]['trigger'] == 'rerun' and x['history'][0]['by'] == 'owner@x.io' and x['history'][0]['status'] == 'done', x['history'][0]
    c, r = await oc('PUT', f"/automations/{a['id']}", {'enabled': False}); assert c == 200
    assert not (await A.db.agent_automations.find_one({'id': a['id']}))['enabled']
    # Edit in Agent Settings: name, instruction and schedule; a new schedule switches it back on; bad input is refused
    c, r = await oc('PUT', f"/automations/{a['id']}", {'name': 'Triage', 'prompt': 'Triage the inbox', 'cron': '0 8,14,20 * * *', 'tz': 'Asia/Ho_Chi_Minh'})
    assert c == 200 and r['automation']['name'] == 'Triage' and r['automation']['schedule'] == '0 8,14,20 * * *' and r['automation']['enabled'], r
    c, r = await oc('GET', '/automations'); x = next(x for x in r['automations'] if x['id'] == a['id'])
    assert x['cron'] == '0 8,14,20 * * *' and x['at'] is None and x['prompt'] == 'Triage the inbox' and x['tz'] == 'Asia/Ho_Chi_Minh'
    c, r = await oc('PUT', f"/automations/{a['id']}", {'at': '2099-01-02 09:00', 'cron': '', 'tz': 'UTC'}); assert c == 200 and 'once at 2099-01-02 09:00' in r['automation']['schedule'], r
    assert (await A.db.agent_automations.find_one({'id': a['id']}))['cron'] is None
    for bad in ({'cron': '* * * * *'}, {'cron': 'nope'}, {'tz': 'Mars/Base'}, {'prompt': ''}, {'at': '2001-01-01 09:00', 'cron': ''}):
        c, r = await oc('PUT', f"/automations/{a['id']}", bad); assert c == 400 and r['error'], (bad, r)
    c, r = await oc('DELETE', f"/automations/{a['id']}"); assert c == 200 and not await A.db.agent_automation_runs.find_one({'auto': a['id']})
    c, r = await oc('GET', '/automations/au_000000000000'); assert c == 404 or c == 405
    print('automations_test ok')

asyncio.run(main())
