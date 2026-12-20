"""Agents and the workspace's Issues (agent_issues.py): create, list, comment, assign, and who may change the status.
Also runs the skill's issue.py against it. Run: PV_SRV=api-py python api-py/tests/agent_issues_test.py"""
import asyncio, base64, contextlib, importlib.util, io, json, os, sys, types, urllib.parse; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import agent_issues as AI

class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()
class Req:
    def __init__(s, o=None, q=None): s.o, s.query_params = o, q or {}
async def jbody(req, lim=8192): return req.o

async def main():
    db = AsyncMongoMockClient()['t']; feed, limit = [], {'block': False}
    async def plan_block(T, what): return Resp(429, {}) if limit['block'] else None
    async def iss_event(bot, typ, text, T): feed.append((bot, typ, text, T))
    BOTS = [{'id': 'brain', 'name': 'Business Owner', 'staffList': [{'name': 'Alex'}]}, {'id': 'max', 'name': 'Marketing', 'staffList': [{'name': 'Max'}]},
            {'id': 'leo', 'name': 'Support', 'staffList': [{'name': 'Leo'}]}, {'id': 'eve', 'name': 'Sales', 'tenant': 't2'}]
    A = types.SimpleNamespace(ISS=db.issues, VER=db.versions, CNT=db.counters, TEN=db.tenants, DEF_T='palverse', ISS_TYPES=['bug', 'feature'], ISS_PRI=['low', 'med', 'high'],
                              BOTS=BOTS, BOT_T={'brain': 't1', 'max': 't1', 'leo': 't1', 'eve': 't2'}, J=lambda c, o: Resp(c, o), jbody=jbody, now_ms=lambda: 1_000,
                              plan_block=plan_block, iss_event=iss_event, broadcast=lambda *a: None)
    store = {}  # stand-ins for app.take_images / take_files and the GridFS bucket
    async def take(o, T, i, key, kind):
        xs = o.get(key) or []
        if len(xs) > 3: return None, f'max 3 {key}'
        if any(not isinstance(x, dict) or 'data' not in x for x in xs): return None, f'{key}: need {{name, data}}'
        out = []
        for x in xs:
            fid = f'{len(store) + 1:032x}'; store[fid] = {'filename': fid, '_id': fid, 'metadata': {'tenant_id': T, 'issue': i}, 'raw': base64.b64decode(x['data'])}
            out.append({'id': fid, 'name': x['name'], 'size': len(store[fid]['raw']), **({'w': 10, 'h': 5, 'type': 'image/webp'} if kind == 'image' else {'type': 'text/plain'})})
        return out, None
    class Files:
        async def find_one(s_, q): f = store.get(q['filename']); return f if f and f['metadata']['tenant_id'] == q['metadata.tenant_id'] else None
    class Bucket:
        async def open_download_stream(s_, fid):
            class St:
                async def read(s2): return store[fid]['raw']
            return St()
    class Sent:
        def __init__(s_, code, data, h): s_.status_code, s_.body, s_.headers = code, data, h
    A.take_images = lambda o, T, i: take(o, T, i, 'images', 'image'); A.take_files = lambda o, T, i: take(o, T, i, 'files', 'file')
    A.GFS_FILES, A.GFS, A.send = Files(), Bucket(), lambda c, d, h: Sent(c, d, h)
    b64 = lambda b: base64.b64encode(b).decode()
    await db.tenants.insert_one({'id': 't1', 'name': 'Acme'})
    await db.versions.insert_one({'tenant_id': 't1', 'name': '1.2', 'status': 'current', 'order': 1})
    own = {'tenant_id': 't1', 'staff': 'max', 'chat': {'by': 'Ada', 'role': 'owner'}}
    auto = {'tenant_id': 't1', 'staff': 'max', 'chat': {'role': 'automation'}}
    leo = {'tenant_id': 't1', 'staff': 'leo', 'chat': {'by': 'Bo', 'role': 'member'}}
    alex = {'tenant_id': 't1', 'staff': 'brain', 'chat': {'by': 'Bo', 'role': 'member'}}
    eve = {'tenant_id': 't2', 'staff': 'eve', 'chat': {'role': 'owner'}}
    told, notes = [], []  # (chat, text) posted; notes kept for agents' next turns
    class Ch:
        async def send(s, A_, wire, chat_id, text): told.append((chat_id, text))
    async def agent_where(A_, T, staff): return None if staff == 'brain' else ({'id': 'w_' + staff}, Ch(), 'chat-' + staff)
    async def person_where(A_, T, x): return ({'id': 'w_max'}, Ch(), 'chat-ada') if x == 'ada@x.io' else None
    async def keep_note(A_, wire, chat_id, hint): notes.append((chat_id, hint))
    async def send_buttons(A_, wire, ch, chat_id, text, kb): told.append((chat_id, text, [b['callback_data'] for b in kb['inline_keyboard'][0]]))
    AI.agent_where, AI.person_where, AI.keep_note, AI.send_buttons = agent_where, person_where, keep_note, send_buttons
    async def settle():
        while AI.PENDING: await asyncio.gather(*list(AI.PENDING))
    async def heard():
        while AI.PENDING: await asyncio.gather(*list(AI.PENDING))
        out = told[:]; told.clear(); return out
    async def call(tok, method, p='', o=None, q=None):
        r = await AI.api(A, Req(o, q), '/api/agent/issues' + p, method, tok); return r.status_code, json.loads(r.body)

    # create: approved for the owner's chat, proposed elsewhere; assignee by name; validation
    c, r = await call(own, 'POST', '', {'title': ' Fix  the\nsignup ', 'description': 'steps', 'type': 'bug', 'priority': 'high', 'assignee': 'Leo'}); assert c == 201, r
    a = r['issue']; assert (a['status'], a['raised_by'], a['assignee'], a['title'], a['target_version']) == ('approved', 'max', 'leo', 'Fix the signup', '1.2'), a
    d = await db.issues.find_one({'id': a['id']}); assert d['product'] == 'Acme' and 'asked by Ada' in d['history'][0]['text'] and d['source'] == {'agent': 'max'}, d
    c, r = await call(auto, 'POST', '', {'title': 'Weekly report broke'}); assert c == 201 and r['issue']['status'] == 'proposed' and r['issue']['type'] == 'feature', r
    b = r['issue']
    for bad in ({}, {'title': ''}, {'title': 'x', 'type': 'idea'}, {'title': 'x', 'priority': 'urgent'}, {'title': 'x', 'assignee': 'nobody'}, {'title': 'x', 'assignee': 'eve'}):
        c, r = await call(own, 'POST', '', bad); assert c in (400, 404) and r['error'], (bad, r)
    limit['block'] = True; assert (await call(own, 'POST', '', {'title': 'x'}))[0] == 429; limit['block'] = False

    # list and filters; another workspace sees nothing
    c, r = await call(leo, 'GET', '', None, {'assignee': 'me', 'status': 'active'}); assert [x['id'] for x in r['issues']] == [a['id']], r
    c, r = await call(leo, 'GET', '', None, {'raised_by': 'Marketing'}); assert [x['id'] for x in r['issues']] == [b['id'], a['id']], r
    assert (await call(leo, 'GET', '', None, {'status': 'nope'}))[0] == 400
    c, r = await call(eve, 'GET'); assert r['issues'] == [] and (await call(eve, 'GET', f'/{a["id"]}'))[0] == 404
    c, r = await call(leo, 'GET', '/agents'); assert [x['id'] for x in r['agents']] == ['brain', 'max', 'leo'] and r['you'] == 'leo', r

    # comment and assign: anyone in the workspace
    c, r = await call(alex, 'POST', f'/{a["id"]}/comment', {'comment': 'seen it'}); assert c == 200 and r['issue']['history'][-1]['text'] == 'seen it (asked by Bo)', r
    assert (await call(alex, 'POST', f'/{a["id"]}/comment', {}))[0] == 400
    c, r = await call(alex, 'POST', f'/{a["id"]}/assign', {'assignee': 'me', 'note': 'I take it'}); assert c == 200 and r['issue']['assignee'] == 'brain', r
    assert (await call(alex, 'POST', f'/{a["id"]}/assign', {'assignee': 'Alex'}))[0] == 409
    c, r = await call(leo, 'POST', f'/{a["id"]}/assign', {'assignee': 'leo'}); assert c == 200 and r['issue']['assignee'] == 'leo', r  # neither owner nor assignee now, still may reassign

    # status: only the owner (max) and the assignee (leo); alex (neither, in a member's chat) is refused
    c, r = await call(alex, 'POST', f'/{a["id"]}/status', {'status': 'open'}); assert c == 403 and 'owner of' in r['error'], r
    c, r = await call(alex, 'PUT', f'/{a["id"]}', {'title': 'x'}); assert c == 403, r
    c, r = await call(leo, 'POST', f'/{a["id"]}/status', {'status': 'in_progress'}); assert c == 200 and r['issue']['status'] == 'open', r
    assert feed[-1][:2] == ('leo', 'task_started')
    assert (await call(leo, 'POST', f'/{a["id"]}/status', {'status': 'open'}))[0] == 409
    assert (await call(leo, 'POST', f'/{a["id"]}/status', {'status': 'released'}))[0] == 400
    c, r = await call(leo, 'POST', f'/{a["id"]}/status', {'status': 'done', 'note': 'fixed'}); assert c == 200 and r['issue']['status'] == 'done', r
    c, r = await call(leo, 'POST', f'/{a["id"]}/status', {'status': 'open'}); assert c == 400 and 'note' in r['error'], r  # reopening needs a note
    c, r = await call(auto, 'POST', f'/{a["id"]}/status', {'status': 'closed'}); assert c == 200 and r['issue']['status'] == 'closed', r  # the owner, in an automation run
    assert (await db.issues.find_one({'id': a['id']}))['closed_by'] == 'max'
    assert (await call(leo, 'POST', f'/{a["id"]}/assign', {'assignee': 'max'}))[0] == 409 and (await call(leo, 'PUT', f'/{a["id"]}', {'title': 'y'}))[0] == 409
    c, r = await call(leo, 'POST', f'/{a["id"]}/status', {'status': 'open', 'note': 'came back'}); assert c == 200 and r['issue']['status'] == 'open', r

    # a proposed issue: its owner cannot approve it outside an owner/admin chat, nor start it before approval
    c, r = await call(auto, 'POST', f'/{b["id"]}/status', {'status': 'approved'}); assert c == 403 and 'approving' in r['error'], r
    c, r = await call(auto, 'POST', f'/{b["id"]}/status', {'status': 'open'}); assert c == 409 and 'approval' in r['error'], r
    c, r = await call({**alex, 'chat': {'by': 'Ada', 'role': 'admin'}}, 'POST', f'/{b["id"]}/status', {'status': 'approved'}); assert c == 200 and r['issue']['status'] == 'approved', r  # for an admin: any issue
    c, r = await call(auto, 'PUT', f'/{b["id"]}', {'priority': 'high', 'title': 'Weekly report broke'}); assert c == 200 and r['issue']['priority'] == 'high' and r['issue']['history'][-1]['text'] == 'edited priority', r
    assert (await call(auto, 'PUT', f'/{b["id"]}', {'priority': 'high'}))[0] == 400
    c, r = await call(leo, 'GET', f'/{b["id"]}'); assert r['issue']['you_may_change_status'] is False and r['issue']['description'] == '', r
    assert (await call(leo, 'GET', '/abc'))[0] == 404 and (await call(leo, 'DELETE', f'/{b["id"]}'))[0] == 405 and (await call(leo, 'GET', '/999'))[0] == 404

    # the owner and the assignee hear of new assignees and statuses in their chats, never the one who made the change
    await heard(); notes.clear()
    c, r = await call(own, 'POST', '', {'title': 'Notify me', 'assignee': 'leo'}); n_ = r['issue']['id']
    t = await heard(); assert [x[0] for x in t] == ['chat-leo'] and f'#{n_} “Notify me” is now assigned to Leo' in t[0][1] and 'by Max' in t[0][1], t
    assert t[0][2] == [f'iss:{n_}:ok', f'iss:{n_}:no', f'iss:{n_}:close'] and '▶️ Execute' in t[0][1], t  # approved: the assignee's buttons
    assert notes and 'you are the assignee of issue' in notes[-1][1] and f'issue.py show {n_}' in notes[-1][1], notes
    await call(leo, 'POST', f'/{n_}/comment', {'comment': 'just a comment'}); assert await heard() == []
    await call(leo, 'POST', f'/{n_}/status', {'status': 'open', 'note': 'starting'})
    t = await heard(); assert [x[0] for x in t] == ['chat-max'] and 'approved → open, by Leo' in t[0][1] and 'Note: starting' in t[0][1], t
    await call(alex, 'POST', f'/{n_}/assign', {'assignee': 'me'})  # Alex has no chat: owner and previous assignee still hear
    t = await heard(); assert sorted(x[0] for x in t) == ['chat-leo', 'chat-max'] and '(was Leo)' in t[0][1], t
    before = {'id': 7, 'title': 'T', 'raised_by': 'ada@x.io', 'assignee': 'leo', 'status': 'open'}
    n0 = len(notes); assert await AI.changed(A, 't1', before, {**before, 'status': 'done'}, 'leo') == ['ada@x.io']  # a person owner: in their chat, no agent note
    assert [x[0] for x in await heard()] == ['chat-ada'] and len(notes) == n0
    AI.spawn(A, 't1', before, dict(before), 'leo'); assert not AI.PENDING  # nothing changed: nothing sent
    # buttons only when there is something to work on: proposed -> none; approval of an assigned one -> buttons; open reassigned -> buttons
    p_ = {'id': 8, 'title': 'P', 'raised_by': 'max', 'assignee': None, 'status': 'proposed'}
    await AI.changed(A, 't1', p_, {**p_, 'assignee': 'leo'}, 'max'); t = await heard(); assert len(t[0]) == 2, t
    await AI.changed(A, 't1', {**p_, 'assignee': 'leo'}, {**p_, 'assignee': 'leo', 'status': 'approved'}, 'brain'); t = await heard()
    assert [len(x) for x in t] == [2, 3], t  # max (owner): text; leo (assignee): buttons
    await AI.changed(A, 't1', {**p_, 'status': 'open', 'assignee': 'leo'}, {**p_, 'status': 'open', 'assignee': 'max'}, 'brain'); t = await heard()
    assert [len(x) for x in t] == [3, 2], t  # max now assignee: buttons; leo (previous): text

    # Execute / Reject / Close in the assignee's chat; Execute first asks the person for their instructions (required)
    fake_sw = types.SimpleNamespace(said=[], prompts=[], busy=False, C=lambda A_: db.convos, W=lambda A_: db.wires)
    async def resume_turn(A_, wid, chat_id, label, text, role=None, via=None):
        fake_sw.prompts.append(text)
        if fake_sw.busy: return None
        t = asyncio.get_running_loop().create_task(asyncio.sleep(0)); return {'outcome': ('done', 'Fixed the link and checked it.')}, t
    async def tell(A_, wid, chat_id, T, text): fake_sw.said.append(text); return True
    fake_sw.resume_turn, fake_sw.tell = resume_turn, tell
    sys.modules['staff_wiring'] = fake_sw
    Msg = lambda uid, text: types.SimpleNamespace(user={'id': uid}, text=text)
    await db.convos.insert_one({'_id': 'cv1', 'wid': 'w_leo', 'chat_id': 'c1', 'paired_by': 'ada@x.io', 'user': {'id': 77, 'name': 'Ada Lovelace'}, 'last_at': 5})
    await db.wires.insert_many([{'id': 'w_leo', 'tenant_id': 't1'}, {'id': 'w_max', 'tenant_id': 't1'}])
    cl = lambda: db.convos.find_one({'_id': 'cv1'})
    runs = []
    async def fake_execute(A_, wire, chat_id, d, who, instructions=''): runs.append((wire['staff'], chat_id, d['id'], d['status'], who, instructions))
    real_execute, AI.execute = AI.execute, fake_execute
    c, r = await call(own, 'POST', '', {'title': 'Run me', 'assignee': 'leo'}); x_ = r['issue']['id']; await heard()
    wl = {'id': 'w_leo', 'tenant_id': 't1', 'staff': 'leo'}
    assert 'now assigned to' in await AI.tap(A, {**wl, 'staff': 'max', 'id': 'w_max'}, x_, 'ok', 'Ada', 'c1')  # not the assignee's chat
    line = await AI.tap(A, wl, x_, 'ok', 'Ada', 'c1', user_id=77, email='ada@x.io'); await settle()
    assert 'reply here with your instructions for Leo' in line and runs == [] and (await cl())['iss_exec']['id'] == x_, line  # nothing starts yet
    assert (await db.issues.find_one({'id': x_}))['status'] == 'approved'
    assert await AI.chat_reply(A, wl, await cl(), Msg(5, 'someone else talking')) is None  # another person: a normal message
    assert 'write a little more' in await AI.chat_reply(A, wl, await cl(), Msg(77, 'go')) and (await cl()).get('iss_exec')  # too short: still waiting
    out = await AI.chat_reply(A, wl, await cl(), Msg(77, 'Use the blue theme and keep the text short')); await settle()
    assert 'working on #' in out and runs == [('leo', 'c1', x_, 'open', 'Ada', 'Use the blue theme and keep the text short')] and not (await cl()).get('iss_exec'), (out, runs)
    h_ = (await db.issues.find_one({'id': x_}))['history'][-1]; assert (h_['by'], h_['to']) == ('ada@x.io', 'open') and 'Instructions: Use the blue theme' in h_['text'], h_
    t = await heard(); assert [y[0] for y in t] == ['chat-max'] and 'approved → open, by Ada Lovelace' in t[0][1] and 'ada@' not in t[0][1], t  # the owner hears, with the person's name; the assignee's own chat is skipped
    assert 'already working' in await AI.tap(A, wl, x_, 'ok', 'Ada', 'c1', user_id=77) and len(runs) == 1  # running: no second run
    line = await AI.tap(A, wl, x_, 'close', 'Ada', 'c1'); assert '✅ Closed by Ada' in line and 'owner is told' in line, line
    d_ = await db.issues.find_one({'id': x_}); assert d_['status'] == 'closed' and d_['closed_by'] == 'leo' and d_['history'][-1]['text'] == "closed by Ada in Leo's chat", d_
    assert 'already closed' in await AI.tap(A, wl, x_, 'no', 'Ada', 'c1') and 'only approved or open' in await AI.tap(A, wl, x_, 'ok', 'Ada', 'c1')
    c, r = await call(own, 'POST', '', {'title': 'Reject me', 'assignee': 'leo'}); y_ = r['issue']['id']
    await AI.tap(A, wl, y_, 'ok', 'Ada', 'c1', user_id=77)
    assert 'does not start' in await AI.chat_reply(A, wl, await cl(), Msg(77, 'cancel')) and not (await cl()).get('iss_exec') and len(runs) == 1
    assert '✖️ Rejected by Ada' in await AI.tap(A, wl, y_, 'no', 'Ada', 'c1') and (await db.issues.find_one({'id': y_}))['status'] == 'rejected'
    assert 'no longer exists' in await AI.tap(A, wl, 99999, 'ok', 'Ada', 'c1')
    await heard(); AI.execute = real_execute

    # the Execute turn: the brain runs with the instructions; a report is kept when the agent did not mark it done; busy -> told, tap again
    c, r = await call(own, 'POST', '', {'title': 'Fix link', 'description': 'the footer link', 'assignee': 'leo'}); z_ = r['issue']['id']; await heard()
    await AI.tap(A, wl, z_, 'ok', 'Ada', 'c1', user_id=77); await AI.chat_reply(A, wl, await cl(), Msg(77, 'Point it to /pricing, not /plans'))
    await settle()
    p0 = fake_sw.prompts[0]
    assert f'issue #{z_}' in p0 and 'the footer link' in p0 and f'issue.py status {z_} done' in p0 and "Ada's instructions" in p0 and 'Point it to /pricing' in p0, p0
    d_ = await db.issues.find_one({'id': z_}); assert d_['history'][-1]['text'] == 'Report: Fixed the link and checked it.' and 'exec_until' not in d_, d_
    fake_sw.busy = True; await AI.tap(A, wl, z_, 'ok', 'Ada', 'c1', user_id=77); await AI.chat_reply(A, wl, await cl(), Msg(77, 'Try once more please'))
    await settle()
    assert fake_sw.said and 'Tap ▶️ Execute again' in fake_sw.said[-1] and 'exec_until' not in await db.issues.find_one({'id': z_}), fake_sw.said
    del sys.modules['staff_wiring']; await heard()

    # done: the owner reviews in its chat with ✅ Close / 🔁 Re-open; reopening asks for the reason (the next message of who tapped)
    sys.modules['staff_wiring'] = fake_sw
    await db.convos.insert_one({'_id': 'cv9', 'wid': 'w_max', 'chat_id': 'c9'})
    conv = lambda: db.convos.find_one({'_id': 'cv9'})
    c, r = await call(own, 'POST', '', {'title': 'Review me', 'assignee': 'leo'}); v_ = r['issue']['id']; await heard()
    await call(leo, 'POST', f'/{v_}/status', {'status': 'done', 'note': 'did it'})
    t = await heard(); assert [(x[0], x[2] if len(x) > 2 else None) for x in t] == [('chat-max', [f'iss:{v_}:shut', f'iss:{v_}:reopen'])] and '🔁 Re-open' in t[0][1], t
    wm = {'id': 'w_max', 'tenant_id': 't1', 'staff': 'max'}
    line = await AI.tap(A, wm, v_, 'reopen', 'Ada', 'c9', user_id=77, email='ada@x.io'); assert 'reply here with why' in line and 'Leo' in line, line
    assert await AI.reopen_reply(A, wm, await conv(), Msg(5, 'not me')) is None and (await conv()).get('iss_reopen')  # someone else: a normal message
    out = await AI.reopen_reply(A, wm, await conv(), Msg(77, 'The button is still broken on iPhone'))
    assert 'open again' in out and not (await conv()).get('iss_reopen'), out
    d_ = await db.issues.find_one({'id': v_}); h_ = d_['history'][-1]
    assert d_['status'] == 'open' and (h_['by'], h_['from'], h_['to']) == ('ada@x.io', 'done', 'open') and 'still broken' in h_['text'], h_
    t = await heard(); assert [x[0] for x in t] == ['chat-leo'] and len(t[0]) == 3 and 'still broken' in t[0][1], t  # the assignee: feedback + Execute; owner skipped
    assert 'still broken' in AI.brief_text(d_)  # Execute's prompt carries the feedback
    await call(leo, 'POST', f'/{v_}/status', {'status': 'done', 'note': 'fixed for iPhone'}); await heard()
    await AI.tap(A, wm, v_, 'reopen', 'Ada', 'c9', user_id=77, email='ada@x.io')
    assert 'stays done' in await AI.reopen_reply(A, wm, await conv(), Msg(77, 'cancel')) and (await db.issues.find_one({'id': v_}))['status'] == 'done'
    line = await AI.tap(A, wm, v_, 'shut', 'Ada', 'c9', user_id=77, email='ada@x.io'); assert '✅ Closed by Ada' in line, line
    d_ = await db.issues.find_one({'id': v_}); assert d_['status'] == 'closed' and d_['closed_by'] == 'ada@x.io', d_
    t = await heard(); assert [x[0] for x in t] == ['chat-leo'] and len(t[0]) == 2, t
    assert 'nothing to review' in await AI.tap(A, wm, v_, 'shut', 'Ada', 'c9', user_id=77)
    # names: the membership's name first, then the linked Telegram account, else the email's first part, never the email
    assert await AI.display_name(A, 't1', 'ada@x.io') == 'Ada Lovelace' and await AI.display_name(A, 't1', 'bo@x.io') == 'bo'
    A.MEM = db.memberships; await db.memberships.insert_one({'tenant_id': 't1', 'email': 'ada@x.io', 'name': 'Ada L.'})
    assert await AI.display_name(A, 't1', 'ada@x.io') == 'Ada L.' and await AI.display_name(A, 't1', 'leo') == 'Leo'
    del A.MEM
    del sys.modules['staff_wiring']

    # attachments: on create, edit (add / remove) and comments; downloads only of this issue's own, in this workspace
    c, r = await call(own, 'POST', '', {'title': 'With a picture', 'images': [{'name': 'shot.png', 'data': b64(b'PNG1')}], 'files': [{'name': 'log.txt', 'data': b64(b'hello')}]}); assert c == 201, r
    w_ = r['issue']['id']; at = r['issue']['attachments']
    assert [(a['name'], a['kind'], a['on']) for a in at] == [('shot.png', 'image', 'issue'), ('log.txt', 'file', 'issue')] and at[0]['width'] == 10, at
    assert (await db.issues.find_one({'id': w_}))['images'][0]['name'] == 'shot.png'
    c, r = await call(own, 'POST', '', {'title': 'Too many', 'images': [{'name': f'{k}.png', 'data': b64(b'x')} for k in range(4)]}); assert c == 400 and 'max 3' in r['error'], r
    c, r = await call(own, 'PUT', f'/{w_}', {'images': [{'name': 'two.png', 'data': b64(b'PNG2')}], 'remove': [at[1]['id']]}); assert c == 200, r
    assert [a['name'] for a in r['issue']['attachments']] == ['shot.png', 'two.png'] and r['issue']['history'][-1]['text'].startswith('edited 1 image(s) added, 1 attachment(s) removed'), r
    assert (await call(own, 'PUT', f'/{w_}', {'remove': ['f' * 32]}))[0] == 400 and (await call(alex, 'PUT', f'/{w_}', {'images': [{'name': 'x.png', 'data': b64(b'x')}]}))[0] == 403  # not owner / assignee
    for k in range(4): assert (await call(own, 'PUT', f'/{w_}', {'images': [{'name': f'm{k}{j}.png', 'data': b64(b'm')} for j in range(2)]}))[0] == 200
    c, r = await call(own, 'PUT', f'/{w_}', {'images': [{'name': 'one.png', 'data': b64(b'o')}]}); assert c == 400 and 'at most 10 images' in r['error'], r  # the issue's own limit
    c, r = await call(leo, 'POST', f'/{w_}/comment', {'images': [{'name': 'reply.webp', 'data': b64(b'RE')}]}); assert c == 200, r  # anyone may comment with images; text optional
    cm = r['issue']['attachments'][-1]; assert (cm['name'], cm['on']) == ('reply.webp', 'comment'), cm
    assert (await call(leo, 'POST', f'/{w_}/comment', {}))[0] == 400
    resp = await AI.api(A, Req(), f'/api/agent/issues/{w_}/attachments/{cm["id"]}', 'GET', leo)
    assert resp.status_code == 200 and resp.body == b'RE' and resp.headers['content-type'] == 'image/webp' and 'reply.webp' in resp.headers['content-disposition'], resp.headers
    assert (await AI.api(A, Req(), f'/api/agent/issues/{w_}/attachments/{at[1]["id"]}', 'GET', leo)).status_code == 404  # removed from the issue
    assert (await AI.api(A, Req(), f'/api/agent/issues/{a["id"]}/attachments/{cm["id"]}', 'GET', leo)).status_code == 404  # another issue's
    assert (await AI.api(A, Req(), f'/api/agent/issues/{w_}/attachments/{cm["id"]}', 'GET', eve)).status_code == 404  # another workspace
    assert (await AI.api(A, Req(), f'/api/agent/issues/{w_}/attachments/{cm["id"]}', 'DELETE', leo)).status_code == 405
    await heard()

    # the skill's commands send what the API expects
    spec = importlib.util.spec_from_file_location('issue', os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../skills/issues/issue.py'))
    sk = importlib.util.module_from_spec(spec); spec.loader.exec_module(sk)
    calls = []
    import tempfile; tmp = tempfile.mkdtemp(); img, note_f = os.path.join(tmp, 'a.png'), os.path.join(tmp, 'n.md')
    open(img, 'wb').write(b'PNGDATA'); open(note_f, 'w').write('# notes')
    def fake(method, path='', body=None): calls.append((method, path, body)); return {}
    sk.api = fake
    for argv in (['create', 'Broken link', '--type', 'bug', '--assignee', 'Max'], ['list', '--status', 'active', '--raised-by', 'me'], ['mine'],
                 ['comment', str(b['id']), 'looking'], ['assign', str(b['id']), 'leo', '--note', 'yours'], ['status', str(b['id']), 'open'],
                 ['edit', str(b['id']), '--priority', 'low', '--image', img], ['show', str(b['id'])], ['comment', str(b['id']), '--file', note_f], ['edit', str(b['id']), '--remove', 'ab' * 16]):
        sys.argv = ['issue.py', *argv]
        with contextlib.redirect_stdout(io.StringIO()): sk.main()
    assert calls[1][1] == '?status=active&raised_by=me' and calls[2][1] == '?assignee=me&status=active', calls
    assert calls[6][2]['images'] == [{'name': 'a.png', 'data': base64.b64encode(b'PNGDATA').decode()}] and calls[6][2]['priority'] == 'low', calls[6]
    assert calls[8] == ('POST', f'/{b["id"]}/comment', {'comment': '', 'files': [{'name': 'n.md', 'data': base64.b64encode(b'# notes').decode()}]}), calls[8]
    assert calls[9][2] == {'remove': ['ab' * 16]}, calls[9]
    for bad in (['comment', '1'], ['create', 'x', '--image', note_f], ['comment', '1', '--image', img, '--image', img, '--image', img, '--image', img]):
        sys.argv = ['issue.py', *bad]
        try:
            with contextlib.redirect_stderr(io.StringIO()): sk.main()
            raise AssertionError(bad)
        except SystemExit: pass
    calls.pop()  # the remove of an id that is not there: refused by the API (tested above)
    for (m, path, body), w, tok in zip(calls, [201] + [200] * 8, [own] + [leo] * 8):
        u = urllib.parse.urlsplit(path); q = dict(urllib.parse.parse_qsl(u.query))
        c, r = await call(tok, m, u.path, body, q); assert c == w, (m, path, body, r)
    print('agent_issues_test ok')

asyncio.run(main())
