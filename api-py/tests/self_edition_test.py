"""PV_EDITION=self (the self-hosted bundle): one workspace (no platform console, none made at setup), and palverse.io's own features
(billing, usage, departments, Remote Agents, the console's workspaces, backups and system settings, early access) are not served.
Through the real router with an in-memory Mongo. Run like plan_limits_test.py."""
import asyncio, json, os, sys; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
os.environ['PV_EDITION'] = 'self'; os.environ['PV_ORIGINS'] = 'http://localhost:8080'
import app as A
from mongomock_motor import AsyncMongoMockClient
from starlette.requests import Request

async def call(method, path, body=None, cookie=''):
    data = json.dumps(body).encode() if body is not None else b''
    h = [(b'content-type', b'application/json'), (b'host', b'palverse.io')] + ([(b'cookie', cookie.encode())] if cookie else [])
    sent = []
    async def rcv():
        if sent: return {'type': 'http.disconnect'}
        sent.append(1); return {'type': 'http.request', 'body': data, 'more_body': False}
    req = Request({'type': 'http', 'method': method, 'path': path, 'raw_path': path.encode(), 'query_string': b'', 'headers': h, 'scheme': 'https', 'server': ('palverse.io', 443), 'client': ('1.2.3.4', 1)}, rcv)
    r = await A.handle(req, path.lstrip('/'))
    return r.status_code, json.loads(r.body or b'{}'), r.headers
def ck(email, T='t1'): return A.session_cookie(email).split(';')[0] + '; pv_t=' + T


async def main():
    db = AsyncMongoMockClient()['palverse']; A.db = db
    for k, v in {'TEN': 'tenants', 'MEM': 'memberships', 'BCF': 'bill_config', 'BAC': 'bill_accounts', 'BLG': 'bill_ledger', 'BSE': 'bill_sessions', 'SBH': 'sb_hires', 'SBS': 'sb_sites', 'SBJ': 'sb_jobs',
                 'INH': 'ins_hires', 'INP': 'ins_profiles', 'INSRC': 'ins_sources', 'INS': 'ins_signals', 'INN': 'ins_needs', 'INE': 'ins_evidence', 'INPA': 'ins_pause', 'ISS': 'issues', 'VER': 'versions',
                 'CNT': 'counters', 'EV': 'events', 'XB': 'bots_extra', 'MA': 'model_assignments', 'BA': 'bot_archive', 'BT': 'bot_tokens', 'CHAT': 'chat', 'BMG': 'bot_managers', 'CONN': 'bot_conn', 'VMH': 'vm_hires', 'VMK': 'vm_keys'}.items():
        setattr(A, k, db[v])
    assert A.SELF_HOSTED
    owner = A.OWNER_EMAIL
    assert A.BOTS == []  # bots.json is not read: the workspace starts with its own agent
    await A.setup_workspaces(owner, 'Lotus Tea', 'Ada', 'Mia')
    assert [t['id'] for t in await db.tenants.find().to_list(None)] == [A.DEF_T]  # no platform console
    await db.tenants.update_one({'id': A.DEF_T}, {'$set': {'settings': {'theme': 'zen', 'metrics': {'pack': 'mine'}}, 'onboarding_pending': True, 'onboarding.character_at': 42}})
    await db.tenants.insert_one({'id': 'legacy', 'settings': None})
    await A.apply_robot_office(db.tenants)
    assert (await A.apply_robot_office(db.tenants)).modified_count == 0
    assert (await db.tenants.find_one({'id': 'legacy'}))['settings'] == A.ROBOT_DESIGN
    t = await db.tenants.find_one({'id': A.DEF_T})
    assert t['onboarding']['character_at'] == 42 and t['settings']['metrics']['pack'] == 'mine'
    await db.tenants.update_one({'id': A.DEF_T}, {'$unset': {'onboarding': ''}})
    team = A.tbots(A.DEF_T)
    assert len(team) == 1 and team[0]['default'] and team[0]['staffList'][0]['name'] == 'Mia' and A.is_boss(team[0]['id']), team  # one agent: the boss
    assert team[0]['id'].startswith('mia-')
    await db.tenants.insert_one({'id': A.ADMIN_T, 'name': 'Platform console', 'admin': True})  # an install from before: it has one
    await db.memberships.insert_one({'tenant_id': A.ADMIN_T, 'email': owner, 'role': 'owner', 'status': 'active'})
    ck = A.session_cookie(owner).split(';')[0] + '; pv_t=' + A.ADMIN_T  # even when the console was the last one chosen
    code, me, _ = await call('GET', '/api/me', cookie=ck)
    assert code == 200 and me['edition'] == 'self' and [t['id'] for t in me['tenants']] == [A.DEF_T] and me['tenant']['id'] == A.DEF_T, me
    assert me['plan'] is None  # the owner's workspace: no plan limits
    st = me['tenant'].get('settings') or {}
    assert all(st[k] == v for k,v in A.ROBOT_DESIGN.items()) and st['look'] == 'robot' and not me['tenant'].get('onboarding_pending'), me['tenant']  # one design, no setup wizard
    code, r, _ = await call('POST', '/api/tenant/settings', {'theme': 'beach'}, cookie=ck); assert code == 404, (code, r)  # the style cannot be changed
    for k, c in (('XB', 'bots_extra'), ('BP', 'bot_profiles'), ('MA', 'model_assignments')): getattr(A, k, None) is not None or setattr(A, k, getattr(db, c))  # set at startup
    code, ob, _ = await call('GET', '/api/onboarding', cookie=ck); g = ob['guide']  # Onboarding: four steps, one open at a time
    assert [x['id'] for x in g['steps']] == ['character', 'brain', 'tools', 'task'] and [x['open'] for x in g['steps']] == [True, False, False, False], g
    assert [t['id'] for t in g['tools'][:2]] == ['googledrive', 'browser'] and g['suggest'] == 'browser', g['tools']  # self-hosted: the browser is the tool offered (9802d06)
    assert g['tools'][0]['needs'] == 'composio' and not g['tools'][0]['ready'], g['tools'][0]  # no Composio yet: it is connected first
    code, r, _ = await call('POST', '/api/onboarding/tool', {'tool': 'browser'}, cookie=ck); assert code == 409, r  # step 3 waits for the brain
    code, r, _ = await call('POST', '/api/onboarding/character', {'name': 'Mia'}, cookie=ck); assert code == 200, r
    code, ob, _ = await call('GET', '/api/onboarding', cookie=ck); g = ob['guide']
    assert g['name'] == 'Mia' and 'gender' not in g and [x['open'] for x in g['steps']] == [False, True, False, False], g
    code, r, _ = await call('POST', '/api/onboarding/rerun', {}, cookie=ck); assert code == 200, r  # Run again: back to step 1, the name kept
    code, ob, _ = await call('GET', '/api/onboarding', cookie=ck); g = ob['guide']
    assert g['name'] == 'Mia' and [x['open'] for x in g['steps']] == [True, False, False, False] and not g['tool'], g
    code, r, _ = await call('POST', '/api/onboarding/character', {'name': 'Mia'}, cookie=ck); assert code == 200, r
    assert not g['hidden']; code, r, _ = await call('POST', '/api/onboarding/hide', {'hidden': True}, cookie=ck); assert code == 200, r  # Don't show this next time
    code, ob, _ = await call('GET', '/api/onboarding', cookie=ck); assert ob['guide']['hidden'] is True, ob['guide']
    await db.staff_brains.insert_one({'id': 'bi_test1', 'tenant_id': A.DEF_T, 'type': 'codex', 'name': 'Codex test'})
    code, pv, _ = await call('GET', '/api/tenant/reset', cookie=ck)
    assert code == 200 and any(x['id'] == 'boss' for x in pv['items']) and pv['brains'] == [{'id': 'bi_test1', 'name': 'Codex test'}], pv  # Reset: each item, and the brains it may delete
    assert not any(x['id'] == 'look' for x in pv['items'])  # the public edition's look is fixed: nothing to reset there
    for k in ('FPH', 'VMH', 'INH', 'SBH'): getattr(A, k, None) is not None or setattr(A, k, getattr(db, k.lower()))  # set at startup, which this test skips
    code, r, _ = await call('POST', '/api/tenant/reset', {'confirm': me['tenant']['name'], 'brains': True}, cookie=ck)
    assert code == 200 and r.get('brains') == ['bi_test1'] and not await db.staff_brains.find_one({'id': 'bi_test1'}), r
    assert not any(me['hired'].values()), me['hired']  # no Website Builder, Customer Insights, Video Maker or Video Transcriber in Tools
    import staff_wiring as SW0
    assert SW0.SELF_OFF_SKILLS >= {'website', 'insights', 'transcriber', 'video-maker'}
    for path in ('/api/members', '/api/billing', '/api/billing/usage', '/api/billing/public', '/api/billing/webhook', '/api/departments', '/api/ra', '/api/ra/usage/server',
                 '/api/admin/tenants', '/api/admin/backups', '/api/admin/settings', '/api/admin/signups', '/api/early-access',
                 '/api/sb', '/api/ins', '/api/ins/quota', '/api/vm', '/api/transcripts', '/api/mail/oauth/callback'):  # and palverse.io's apps and sign-ins
        assert (await call('GET', path, cookie=ck))[0] == 404, path
    assert (await call('GET', '/api/issues', cookie=ck))[0] == 200  # the workspace's own features stay
    # never palverse.io: bots send events here; Telegram needs this install's own https address; skills call this API
    import staff_wiring as SW, protocol
    assert A.BASE == protocol.BASE == 'http://localhost:8080', (A.BASE, protocol.BASE)
    assert SW.hook_origin(A) is None  # Telegram cannot reach http://localhost: polling, never palverse.io
    A.ORIGINS = ('https://team.example.com',); assert SW.hook_origin(A) == 'https://team.example.com'
    boss = A.tbots(A.DEF_T)[0]['id']
    for path in (f'/api/wiring/{boss}/workspace/export', f'/api/wiring/{boss}/workspace/imports'):  # no export or import in this edition
        code, d, _ = await call('GET' if path.endswith('export') else 'POST', path, {} if path.endswith('imports') else None, cookie=ck)
        assert code == 404 and 'edition' in d.get('error', ''), (path, code, d)
    # Telegram on http://localhost: connecting a bot sets no webhook (polling), and Palverse fetches its updates itself
    A.ORIGINS = ('http://localhost:8080',)
    calls, sent = [], []
    def fake_tg(token, method, params=None, timeout=20, *, upload=None):
        calls.append(method)
        if method == 'getMe': return {'id': 42, 'username': 'lotus_bot', 'first_name': 'Lotus', 'is_bot': True}
        if method == 'sendMessage': sent.append(params['text']); return {}
        if method == 'getUpdates':
            if params['offset'] == 0: return [{'update_id': 7, 'message': {'message_id': 1, 'chat': {'id': 555, 'type': 'private'}, 'from': {'id': 9, 'first_name': 'Ann'}, 'text': 'hello'}}]
            __import__('time').sleep(0.05); return []  # nothing new
        return True
    SW.tg_call = fake_tg; A.enc_key = lambda t: 'enc:' + t; A.dec_key = lambda e: e[4:]
    wire = {'id': 'sw_' + 'a' * 16, 'tenant_id': A.DEF_T, 'staff': boss}
    ch = await SW.CHANNELS['telegram_bot'].setup(A, wire, {'token': '123456789:' + 'A' * 35})
    assert ch['mode'] == 'polling' and 'hook_hash' not in ch and 'setWebhook' not in calls and 'deleteWebhook' in calls, (ch, calls)
    await A.db.staff_wiring.insert_one({**wire, 'channel': ch, 'enabled': True})
    SW.POLL_WAIT = 0; task = asyncio.create_task(SW.poll_bot(A, wire['id']))
    for _ in range(200):
        if sent: break
        await asyncio.sleep(0.02)
    await A.db.staff_wiring.update_one({'id': wire['id']}, {'$set': {'channel.mode': 'webhook'}})  # moved to webhooks: the loop ends
    await asyncio.wait_for(task, 10)
    assert (await A.db.staff_wiring.find_one({'id': wire['id']}))['channel']['offset'] == 8 and calls.count('sendMessage') == 1  # each update handled once
    assert sent and 'private' in sent[0], sent  # the message reached the agent's chat handling (not linked yet: it says how)
    # the boss has its browser from the start (self-hosted); the catalog offers it only in this edition
    async def cat(A_, fresh=False, tenant=None): return {'skills': [{'id': 'browser'}, {'id': 'agent-team'}, {'id': 'email'}], 'permissions': []}
    SW.skills_catalog = cat
    assert {'browser', 'agent-team'} <= await SW.auto_skills(A, boss), await SW.auto_skills(A, boss)
    A.add_bot({'id': 'kai-' + A.DEF_T, 'name': 'Helper', 'zone': 'Open space', 'color': '#123456', 'staffList': [{'name': 'Kai'}], 'tenant': A.DEF_T, 'custom': True})
    assert 'browser' not in await SW.auto_skills(A, 'kai-' + A.DEF_T)  # other agents get it when an owner ticks it
    import tool_accounts as TACC; assert TACC.oauth_cfg() == {}  # no Gmail / Outlook sign-in for Email
    print('self edition OK')

asyncio.run(main())
