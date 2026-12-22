"""Agents → Chat (app_chat.py) and Sessions (remote_agents.ws_api), through the real router with an in-memory Mongo: a fake brain
answers chat turns (its own app_chats collection, history sent along, stop, clear); Sessions shows only this workspace's sessions
from a fake agent host and finds no other workspace's session. Owner/admin only. Run like plan_limits_test.py."""
import asyncio, json, os, sys; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
os.environ['PV_EDITION'] = 'self'
import app as A
from mongomock_motor import AsyncMongoMockClient
from starlette.requests import Request

async def call(method, path, body=None, cookie='', bearer=''):
    data = json.dumps(body).encode() if body is not None else b''
    h = [(b'content-type', b'application/json'), (b'host', b'palverse.io')] + ([(b'cookie', cookie.encode())] if cookie else [])
    if bearer: h.append((b"authorization", ("Bearer " + bearer).encode()))
    sent = []
    async def rcv():
        if sent: return {'type': 'http.disconnect'}
        sent.append(1); return {'type': 'http.request', 'body': data, 'more_body': False}
    req = Request({'type': 'http', 'method': method, 'path': path, 'raw_path': path.encode(), 'query_string': b'', 'headers': h, 'scheme': 'https', 'server': ('palverse.io', 443), 'client': ('1.2.3.4', 1)}, rcv)
    r = await A.handle(req, path.lstrip('/'))
    try: return r.status_code, json.loads(r.body or b'{}'), r.headers
    except ValueError: return r.status_code, r.body, r.headers  # a download
def ck(email, T='t1'): return A.session_cookie(email).split(';')[0] + '; pv_t=' + T
import types
import staff_wiring as SW, remote_agents as RAG, app_chat as APC


class FakeBrain:
    type, label, owner_only = 'fake', 'Fake', False
    def __init__(self): self.seen = []
    async def run(self, A, ctx):
        self.seen.append(ctx)
        if 'slow' in ctx['text']: await asyncio.sleep(30)
        ctx['usage'] = {'input_tokens': 10, 'cache_read_input_tokens': 90, 'output_tokens': 7}
        ctx['turn'] = {'model': 'fake-1', 'context': 100, 'window': 1000, 'ms': 1500}
        return f"hi {ctx['user']['name']}, you said: {ctx['text'].split('] ', 1)[-1]}"
    async def reset(self, A, ctx): ctx['state'].clear()
    async def stop(self, A, ctx): return False


async def until(f, n=200):
    for _ in range(n):
        if await f(): return
        await asyncio.sleep(0.01)
    raise AssertionError('timed out')


async def main():
    db = AsyncMongoMockClient()['palverse']; A.db = db
    for k, v in {'TEN': 'tenants', 'MEM': 'memberships', 'BCF': 'bill_config', 'BAC': 'bill_accounts', 'BLG': 'bill_ledger', 'BSE': 'bill_sessions', 'SBH': 'sb_hires', 'SBS': 'sb_sites', 'SBJ': 'sb_jobs',
                 'INH': 'ins_hires', 'INP': 'ins_profiles', 'INSRC': 'ins_sources', 'INS': 'ins_signals', 'INN': 'ins_needs', 'INE': 'ins_evidence', 'INPA': 'ins_pause', 'ISS': 'issues', 'VER': 'versions',
                 'CNT': 'counters', 'EV': 'events', 'XB': 'bots_extra', 'MA': 'model_assignments', 'BA': 'bot_archive', 'BT': 'bot_tokens', 'CHAT': 'chat', 'BMG': 'bot_managers', 'CONN': 'bot_conn', 'VMH': 'vm_hires', 'VMK': 'vm_keys'}.items():
        setattr(A, k, db[v])
    owner = A.OWNER_EMAIL
    await A.setup_workspaces(owner, 'Lotus Tea', 'Ada', 'Mia')
    boss = A.tbots(A.DEF_T)[0]['id']
    await db.tenants.insert_one({'id': 'other', 'name': 'Other'}); A.add_bot({'id': 'zed-other', 'name': 'Zed', 'zone': 'Open space', 'color': '#123456', 'staffList': [{'name': 'Zed'}], 'tenant': 'other'})
    await db.memberships.insert_one({'tenant_id': A.DEF_T, 'email': 'mem@pv.io', 'role': 'member', 'status': 'active'})
    ck = A.session_cookie(owner).split(';')[0] + '; pv_t=' + A.DEF_T
    mem = A.session_cookie('mem@pv.io').split(';')[0] + '; pv_t=' + A.DEF_T

    # The Mac token works without a browser session and cannot access other APIs.
    import accounts as ACC
    await ACC.set_password(A, owner, 'desktop test password')
    code, result, headers = await call('POST', '/api/auth/password', {'email': owner, 'password': 'desktop test password', 'desktop': 'chat'})
    assert code == 200 and 'set-cookie' not in headers, code
    token = result['chat_token']
    assert (await call('GET', '/api/me', bearer=token))[1]['email'] == owner
    assert (await call('GET', '/api/agentchat', bearer=token))[0] == 200
    assert (await call('GET', '/api/activity', bearer=token))[0] == 401
    ses = '/api/sessions/claude/ra_0123456789ab'  # a chat's steps: read only (the session is checked by Sessions' own route)
    assert (await call('GET', ses, bearer=token))[0] != 401
    assert (await call('POST', ses + '/stop', {}, bearer=token))[0] == 401
    assert (await call('DELETE', ses, bearer=token))[0] == 401
    assert (await call('GET', '/api/sessions/claude', bearer=token))[0] == 401
    pool = '/api/wiring/_/brain-pool'
    assign = '/api/wiring/' + boss + '/brain'
    assert (await call('GET', '/api/wiring/' + boss, bearer=token))[0] == 401
    code, created, _ = await call('POST', pool, {'name': 'Desktop', 'type': 'codex', 'auth': 'login'}, bearer=token)
    assert code == 201, created
    ident = created['id']
    assert (await call('PUT', assign, {'id': ident}, bearer=token))[0] == 409
    await SW.P(A).update_one({'id': ident}, {'$set': {'verified_by_environment': {SW.verification_scope(A): 1}}})
    assert (await call('PUT', assign, {'id': ident, 'tools': []}, bearer=token))[0] == 400
    code, result, _ = await call('PUT', assign, {'id': ident}, bearer=token)
    assert code == 200 and result == {'ok': True}, result
    assert (await call('PUT', pool + '/' + ident, {'name': 'Renamed'}, bearer=token))[0] == 200
    assert (await call('PUT', '/api/wiring/_/brain-rotation', {'enabled': True, 'order': [ident]}, bearer=token))[0] == 200
    code, info, _ = await call('GET', '/api/wiring', bearer=token)
    assert code == 200 and info['pool'][0]['name'] == 'Renamed' and info['rotation']['enabled'], info
    assert info['staff'][0]['wiring'] == {'brain': {'id': ident}} and 'llm' not in info
    assert (await call('DELETE', pool + '/' + ident, {}, bearer=token))[0] == 409
    assert (await call('DELETE', assign, bearer=token))[0] == 200
    assert (await call('DELETE', pool + '/' + ident, {}, bearer=token))[0] == 200
    await SW.W(A).delete_one({'staff': boss})
    await SW.RT(A).delete_one({'_id': A.DEF_T})
    assert (await call('POST', '/api/auth/chat/logout', bearer=token))[0] == 200
    assert (await call('GET', '/api/agentchat', bearer=token))[0] == 401

    # Chat: the agents; an agent without a wiring cannot answer yet
    code, d, _ = await call('GET', '/api/agentchat', cookie=ck)
    assert code == 200 and d['agents'] == [{'staff': boss, 'name': 'Mia', 'role': 'Business Owner', 'boss': True, 'brain': None}], d
    assert (await call('POST', f'/api/agentchat/{boss}', {'text': 'hello'}, cookie=ck))[0] == 409
    fb = SW.BRAINS['fake'] = FakeBrain()
    await db.staff_wiring.insert_one({'id': 'sw_' + '0' * 16, 'tenant_id': A.DEF_T, 'staff': boss, 'brain': {'type': 'fake', 'name': 'Fake brain'}, 'enabled': True})
    wid, chat = 'sw_' + '0' * 16, 'app:' + owner
    assert (await call('GET', '/api/agentchat', cookie=ck))[1]['agents'][0]['model'] == 'Fake · default model'
    log = lambda: call('GET', f'/api/agentchat/{boss}', cookie=ck)
    async def replies(n):
        async def ok(): d = (await log())[1]; return not d['busy'] and sum(1 for m in d['log'] if m['r'] != 'user') >= n
        await until(ok); return (await log())[1]['log']
    # a message goes through the same path as Telegram: a linked chat, the reply with its status line
    assert (await call('POST', f'/api/agentchat/{boss}', {'text': 'hello'}, cookie=ck))[0] == 202
    L = await replies(1)
    assert [m['r'] for m in L] == ['user', 'out'] and L[1]['t'].endswith('you said: hello') and 'Input tokens' not in L[1]['t'], L  # no footer: the status line
    assert {k: L[1]['m'][k] for k in ('ok', 'ms', 'model', 'in', 'out', 'context', 'window')} == {'ok': True, 'ms': 1500, 'model': 'Fake · fake-1', 'in': 100, 'out': 7, 'context': 100, 'window': 1000}, L[1]
    conv = await db.staff_convos.find_one({'wid': wid, 'chat_id': chat})
    assert conv['paired_by'] == owner and conv['user']['id'] == owner  # like a Telegram chat its owner linked
    assert fb.seen[0]['role'] == 'owner' and fb.seen[0]['email'] == owner and fb.seen[0]['channel_label'] == 'the Palverse app chat'
    assert (await call('POST', f'/api/agentchat/{boss}', {'text': 'again'}, cookie=ck))[0] == 202; await replies(2)
    assert [x['t'].split('] ', 1)[-1] for x in fb.seen[1]['recent']][:1] == ['hello']  # the chat's history goes along
    # commands, as in Telegram
    assert (await call('POST', f'/api/agentchat/{boss}', {'text': '/help'}, cookie=ck))[0] == 202
    L = await replies(3); assert '/automations' in L[-1]['t'] and 'm' not in L[-1], L[-1]
    # an automation set up in this chat runs here and reports here
    import automations as AUT
    au = {'id': 'au_' + '1' * 12, 'tenant_id': A.DEF_T, 'staff': boss, 'wid': wid, 'chat_id': chat, 'name': 'Daily hello', 'prompt': 'say good morning',
          'enabled': True, 'run_now': True, 'run_kind': 'manual', 'run_by': owner, 'tz': 'UTC', 'cron': '0 9 * * *', 'next_at': 0, 'by': owner}
    await AUT.coll(A).insert_one(dict(au)); await AUT.fire(A, au)
    L = await replies(4); assert 'say good morning' in L[-1]['t'] and fb.seen[-1]['role'] == 'automation', L[-1]
    # notices reach the in-app chat too
    assert await SW.send_notice(A, A.DEF_T, boss, '🔧 Tools changed') == 1
    assert (await log())[1]['log'][-1] == {**(await log())[1]['log'][-1], 'r': 'out', 't': '🔧 Tools changed'}
    # a file the agent sends: downloadable from the chat
    await SW.APP.send_file(A, SW.app_wire({'id': wid}), chat, 'report.txt', __import__('base64').b64encode(b'the report').decode())
    f = (await log())[1]['log'][-1]; assert f['r'] == 'file' and f['name'] == 'report.txt', f
    code, body, hdr = await call('GET', f'/api/agentchat/{boss}/file/{f["fid"]}', cookie=ck)
    assert code == 200 and body == b'the report' and 'attachment' in hdr['content-disposition'], hdr
    # stop a long turn, then a new conversation
    assert (await call('POST', f'/api/agentchat/{boss}', {'text': 'slow one'}, cookie=ck))[0] == 202
    await until(lambda: asyncio.sleep(0, (wid, chat) in SW.RUNS))
    assert (await call('DELETE', f'/api/agentchat/{boss}', cookie=ck))[0] == 409  # stop first
    assert (await call('POST', f'/api/agentchat/{boss}/stop', {}, cookie=ck))[0] == 202
    async def stopped(): return any('Stopped' in m.get('t', '') for m in (await log())[1]['log'])
    await until(stopped)
    async def idle(): return not (await log())[1]['busy']
    await until(idle)
    assert (await call('DELETE', f'/api/agentchat/{boss}', cookie=ck))[0] == 202
    async def fresh(): L = (await log())[1]['log']; return [m['t'] for m in L] == ['🆕 New conversation started.']
    await until(fresh)
    assert await db.staff_convos.count_documents({'wid': wid, 'chat_id': chat}) == 1  # the same linked chat, a new conversation
    # nobody else's agent, and members cannot chat
    assert (await call('GET', '/api/agentchat/zed-other', cookie=ck))[0] == 404
    assert (await call('GET', '/api/agentchat', cookie=mem))[0] == 403

    deleted, host = [], {'bundle': True, 'restarts': 0}
    async def remote(A_, method, path, body=None, timeout=60):
        if method == 'DELETE': deleted.append(path); return 200, {}
        if path.startswith('/claude?'): return 200, {'sessions': [{'id': 'ra_' + 'b' * 12, 'tenant': A.DEF_T, 'agent': boss, 'title': 'ours', 'status': 'running'},
                                                                  {'id': 'ra_' + 'c' * 12, 'tenant': 'other', 'agent': 'zed-other', 'title': 'theirs', 'status': 'running'}], 'host': [{'pid': 1}], 'max_running': 2}
        if path.startswith('/claude/ra_bbbbbbbbbbbb'): return 200, {'session': {'id': 'ra_' + 'b' * 12, 'tenant': A.DEF_T}, 'events': [], 'next': 0}
        if path.startswith('/claude/ra_cccccccccccc'): return 200, {'session': {'id': 'ra_' + 'c' * 12, 'tenant': 'other'}, 'events': [], 'next': 0}
        if path == '/status': return 200, {'claude': {'installed': True, 'running': 0, 'max_running': 2, 'login': {'email': 'secret@host'}}, 'grid': {}}
        if path == '/self': return (200, {'restart': True}) if host['bundle'] else (404, {'error': 'Not found'})
        if path == '/restart' and method == 'POST': host['restarts'] += 1; return 200, {'ok': True}
        return 404, {'error': 'unexpected ' + path}
    RAG.remote = remote; RAG.config = lambda A_, filename='remote-agents.json': {'url': 'http://agent', 'token': 'x'}

    # Sessions: only this workspace's, no host details; another workspace's session is not found
    code, d, _ = await call('GET', '/api/sessions/claude', cookie=ck)
    assert code == 200 and [s['title'] for s in d['sessions']] == ['ours'] and d['sessions'][0]['agent_name'] == 'Mia' and d['host'] == [], d
    code, d, _ = await call('GET', '/api/sessions', cookie=ck)
    assert d['claude'] == {'installed': True, 'running': 0, 'max_running': 2}, d  # not the host's login
    assert (await call('GET', '/api/sessions/claude/ra_bbbbbbbbbbbb', cookie=ck))[0] == 200
    assert (await call('GET', '/api/sessions/claude/ra_cccccccccccc', cookie=ck))[0] == 404
    assert (await call('DELETE', '/api/sessions/claude/ra_cccccccccccc', cookie=ck))[0] == 404
    assert (await call('POST', '/api/sessions/claude', {'prompt': 'x', 'staff': 'zed-other'}, cookie=ck))[0] == 400
    assert (await call('POST', '/api/sessions/claude', {'prompt': 'x'}, cookie=ck))[0] == 400  # never the host's own login
    assert (await call('GET', '/api/sessions/chrome', cookie=ck))[0] == 404
    assert (await call('GET', '/api/sessions/claude', cookie=mem))[0] == 403
    # System status: version, the gateway, this workspace's running sessions (not the other's), restart only on the bundle's agent
    code, d, _ = await call('GET', '/api/system', cookie=ck)
    assert code == 200 and d['version'] == A.VERSION and d['edition'] == 'self' and d['sessions'] == 1 and d['restartable'], d
    assert d['gateway'] == {'configured': True, 'running': True, 'error': None, 'claude_installed': True, 'running_total': 0, 'max_running': 2}, d
    assert (await call('POST', '/api/system/restart-gateway', {}, cookie=ck))[0] == 202 and host['restarts'] == 1
    host['bundle'] = False  # a shared agent host (palverse.io's): its operator restarts it
    assert not (await call('GET', '/api/system', cookie=ck))[1]['restartable']
    assert (await call('POST', '/api/system/restart-gateway', {}, cookie=ck))[0] == 409 and host['restarts'] == 1
    assert (await call('GET', '/api/system', cookie=mem))[0] == 403
    import app_chat as APC0  # images the agent sends show in the chat: by their bytes, never SVG
    assert APC0.image_type(b'\x89PNG\r\n\x1a\n....') == 'image/png' and APC0.image_type(b'\xff\xd8\xff\xe0') == 'image/jpeg' and APC0.image_type(b'RIFF1234WEBPVP8 ') == 'image/webp'
    assert APC0.image_type(b'<svg xmlns=') is None and APC0.image_type(b'') is None
    print('agent chat and sessions OK')

asyncio.run(main())
