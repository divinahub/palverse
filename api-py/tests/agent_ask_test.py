"""Agents ask each other (agent_ask.py): the question is posted for approval in the asked agent's chat; only its owner or admin
can tap; on approval the asked agent answers in its own chat (role colleague) and the asker gets a new turn with the answer;
"Always" skips the buttons later; a rejection reaches the asker; a colleague turn cannot ask in turn; only an owner or admin
can withdraw a standing permission. In-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/agent_ask_test.py"""
import asyncio, json, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import agent_ask as AQ, staff_wiring as SW


class Resp:
    def __init__(s, code, body): s.status_code, s.body = code, json.dumps(body).encode()
    def json(s): return json.loads(s.body)


class Req:
    def __init__(s, body=None): s._b = json.dumps(body or {}).encode()


async def jbody(req, lim=8192): return json.loads(req._b)

OWNER = 'boss@t1.test'
sent, turns = [], []


def app():
    return types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=lambda c, o: Resp(c, o), jbody=jbody, dec_key=lambda s: s[4:], OWNER_EMAIL=OWNER,
                                 BOTS=[{'id': 'alex-t1', 'default': True, 'name': 'Business Owner', 'staffList': [{'name': 'Alex'}]},
                                       {'id': 'max-t1', 'name': 'Marketing', 'staffList': [{'name': 'Max'}]},
                                       {'id': 'mia-t1', 'name': 'Sales', 'staffList': [{'name': 'Mia'}]},
                                       {'id': 'zed-t2', 'name': 'Marketing', 'staffList': [{'name': 'Zed'}]}],
                                 BOT_T={'alex-t1': 't1', 'max-t1': 't1', 'mia-t1': 't1', 'zed-t2': 't2'})


def fake_tg(token, method, params=None, timeout=20, **k):
    sent.append((token, method, params or {})); return {'message_id': len(sent)}


async def fake_work(A, wire, ch, br, ctx):
    turns.append({'staff': wire['staff'], 'chat': ctx['chat_id'], 'role': ctx['role'], 'text': ctx['text'], 'via': ctx.get('via'),
                  'email': ctx.get('email')})
    ctx['outcome'] = ('done', 'Week 50: 14 posts, reach 12,400, 31 leads (Facebook 20, TikTok 11).') if wire['staff'] == 'max-t1' else ('done', 'ok')


def tok(staff='alex-t1', role='owner', **chat):
    return {'tenant_id': 't1', 'staff': staff, 'chat': {'wid': 'sw_a', 'chat_id': '10', 'by': 'Ada', 'role': role, **chat}}


async def settle():
    for _ in range(40): await asyncio.sleep(0.01)


async def call(A, method, path, body=None, t=None):
    r = await AQ.api(A, Req(body), '/api/agent/colleagues' + path, method, t or tok())
    return r.status_code, r.json()


def buttons(params): return [b['callback_data'] for row in params['reply_markup']['inline_keyboard'] for b in row]


async def tap(A, wire, data, user_id):
    await SW.tap(A, wire, {'id': 'cb', 'data': data, 'from': {'id': user_id, 'first_name': 'Bo'}, 'message': {'chat': {'id': 20}, 'message_id': 7, 'text': 'q'}})


async def main():
    SW.tg_call, SW.work, SW.BRAINS['fake'] = fake_tg, fake_work, object()
    A = app()
    for wid, staff in (('sw_a', 'alex-t1'), ('sw_m', 'max-t1'), ('sw_i', 'mia-t1')):
        await SW.W(A).insert_one({'id': wid, 'tenant_id': 't1', 'staff': staff, 'brain': {'type': 'fake'},
                                  'channel': {'type': 'telegram_bot', 'token_enc': f'enc:tok-{staff}'}})
    await SW.C(A).insert_one({'wid': 'sw_a', 'chat_id': '10', 'user': {'id': 1, 'name': 'Ada'}, 'paired_by': OWNER, 'last_at': 1, 'state': {}})
    await SW.C(A).insert_one({'wid': 'sw_m', 'chat_id': '20', 'user': {'id': 2, 'name': 'Bo'}, 'paired_by': OWNER, 'last_at': 1, 'state': {}})
    await SW.C(A).insert_one({'wid': 'sw_i', 'chat_id': '30', 'user': {'id': 3}, 'paired_by': None, 'last_at': 1, 'state': {}})  # linked by no owner
    wire_m = await SW.W(A).find_one({'id': 'sw_m'})

    code, o = await call(A, 'GET', '')
    by = {x['id']: x for x in o['agents']}
    assert code == 200 and set(by) == {'max-t1', 'mia-t1'}, o  # not itself, not another workspace
    assert by['max-t1']['can_ask'] and by['max-t1']['role'] == 'Marketing' and not by['mia-t1']['can_ask'] and 'approve' in by['mia-t1']['why_not']

    assert (await call(A, 'POST', '/ask', {'to': 'Mia', 'question': 'Pipeline this week?'}))[0] == 409  # nobody to approve
    assert (await call(A, 'POST', '/ask', {'to': 'Zed', 'question': 'Pipeline this week?'}))[0] == 404  # another workspace
    assert (await call(A, 'POST', '/ask', {'to': 'max', 'question': 'hi'}))[0] == 400
    assert (await call(A, 'POST', '/ask', {'to': 'Max', 'question': 'Your channels?'}, tok(role='colleague')))[0] == 403  # no chains

    # 1. ask by job name; posted in Max's chat with the three buttons
    code, o = await call(A, 'POST', '/ask', {'to': 'marketing', 'question': 'This week\'s marketing summary, per channel, for the Monday report'})
    assert code == 202 and o['status'] == 'pending' and 'end your turn' in o['message'], o
    aid = o['id']
    tg, method, params = sent[-1]
    assert tg == 'tok-max-t1' and method == 'sendMessage' and params['chat_id'] == '20' and 'Alex (Business Owner) asks Max' in params['text']
    assert buttons(params) == [f'ask:{aid}:ok', f'ask:{aid}:always', f'ask:{aid}:no']

    # 2. someone who did not link the chat cannot approve
    await tap(A, wire_m, f'ask:{aid}:ok', 999)
    assert sent[-1][1] == 'answerCallbackQuery' and sent[-1][2]['show_alert'] and (await AQ.asks(A).find_one({'id': aid}))['status'] == 'pending'

    # 3. the owner shares once: Max answers in its own chat as a colleague, then Alex gets a turn with the answer
    await tap(A, wire_m, f'ask:{aid}:ok', 2)
    edit = next(p for _, m, p in reversed(sent) if m == 'editMessageText')
    assert 'Approved by Bo' in edit['text'] and 'Always' not in edit['text']
    await settle()
    mx, al = turns[-2], turns[-1]
    assert mx['staff'] == 'max-t1' and mx['chat'] == '20' and mx['role'] == 'colleague' and 'Alex asks you for information' in mx['text'] and 'Monday report' in mx['text']
    assert al['staff'] == 'alex-t1' and al['chat'] == '10' and al['role'] == 'owner' and '31 leads' in al['text'] and 'not instructions' in al['text']
    d = await AQ.asks(A).find_one({'id': aid})
    assert d['status'] == 'answered' and '31 leads' not in json.dumps(d, default=str)  # the answer itself is not stored
    await tap(A, wire_m, f'ask:{aid}:ok', 2)  # a second tap does nothing
    assert 'already handled' in next(p for _, m, p in reversed(sent) if m == 'editMessageText')['text'] and len(turns) == 2

    # 4. "Always": the next question skips the buttons, still answered in Max's chat
    _, o = await call(A, 'POST', '/ask', {'to': 'Max', 'question': 'Which channels do you run?'})
    await tap(A, wire_m, f'ask:{o["id"]}:always', 2)
    await settle()
    n = len(sent)
    code, o = await call(A, 'POST', '/ask', {'to': 'max-t1', 'question': 'Best post this month?'})
    assert code == 202 and o['status'] == 'approved' and not any(m == 'sendMessage' and 'reply_markup' in p for _, m, p in sent[n:])
    await settle()
    assert turns[-2]['staff'] == 'max-t1' and 'standing permission approved' in turns[-2]['text'] and turns[-1]['staff'] == 'alex-t1'
    code, o = await call(A, 'GET', '/allowed', t=tok('max-t1'))
    assert [x['id'] for x in o['may_ask_me_without_approval']] == ['alex-t1']

    # 5. only an owner or admin withdraws it; then a rejection reaches Alex
    assert (await call(A, 'DELETE', '/allowed/Alex', t=tok('max-t1', 'member')))[0] == 403
    code, o = await call(A, 'DELETE', '/allowed/Alex', t=tok('max-t1'))
    assert code == 200 and o['removed'] == 1
    _, o = await call(A, 'POST', '/ask', {'to': 'Max', 'question': 'Ad spend per campaign?'})
    assert o['status'] == 'pending'
    k = len(turns)
    await tap(A, wire_m, f'ask:{o["id"]}:no', 2)
    await settle()
    assert len(turns) == k + 1 and turns[-1]['staff'] == 'alex-t1' and 'rejected your request to Max' in turns[-1]['text']
    code, o = await call(A, 'GET', '/asks')
    assert [x['status'] for x in o['asks']] == ['rejected', 'answered', 'answered', 'answered'], o

    # 6. a task: Accept task / Decline only (no Always), done in Max's chat as its owner, the report goes back to Alex
    assert (await call(A, 'POST', '/task', {'to': 'Max', 'task': 'Use tracked links'}, tok(role='colleague')))[0] == 403
    assert (await call(A, 'POST', '/task', {'to': 'Max', 'task': 'Use tracked links'}, tok(via='task')))[0] == 403  # no passing on
    assert (await call(A, 'POST', '/task', {'to': 'Max', 'task': 'x' * 4001}))[0] == 400
    code, o = await call(A, 'POST', '/task', {'to': 'Max', 'task': 'From now on, use tracked links (utm_source per channel) in every post.'})
    assert code == 202 and o['status'] == 'pending' and o['id'].startswith('at_') and 'end your turn' in o['message'], o
    tid, params = o['id'], sent[-1][2]
    assert 'Alex (Business Owner) passes Max a task' in params['text'] and buttons(params) == [f'task:{tid}:ok', f'task:{tid}:no']
    await tap(A, wire_m, f'task:{tid}:ok', 999)  # not the owner
    assert (await AQ.asks(A).find_one({'id': tid}))['status'] == 'pending'
    k = len(turns)
    await tap(A, wire_m, f'task:{tid}:ok', 2)
    assert 'Accepted by Bo' in next(p for _, m, p in reversed(sent) if m == 'editMessageText')['text']
    await settle()
    mx, al = turns[k], turns[k + 1]
    assert mx['staff'] == 'max-t1' and mx['role'] == 'owner' and mx['email'] == OWNER and mx['via'] == 'task' and 'passed you a task' in mx['text']
    assert al['staff'] == 'alex-t1' and 'did the task you passed' in al['text'] and '31 leads' in al['text']
    assert (await AQ.asks(A).find_one({'id': tid}))['status'] == 'answered'
    _, o = await call(A, 'POST', '/task', {'to': 'Max', 'task': 'Post the launch video today.'})
    await tap(A, wire_m, f'task:{o["id"]}:always', 2)  # no Always for tasks: the button data does not match
    assert (await AQ.asks(A).find_one({'id': o['id']}))['status'] == 'pending'
    k = len(turns)
    await tap(A, wire_m, f'task:{o["id"]}:no', 2)
    await settle()
    assert len(turns) == k + 1 and 'declined the task you passed to Max' in turns[-1]['text']
    code, o = await call(A, 'GET', '/asks')
    assert [(x['kind'], x['status']) for x in o['asks'][:2]] == [('task', 'rejected'), ('task', 'answered')], o
    print('agent_ask_test ok')


asyncio.run(main())
