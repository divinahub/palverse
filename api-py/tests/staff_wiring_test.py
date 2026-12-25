"""Staff wiring: settings API, Telegram webhook auth, pairing, router commands and Claude Code and Codex brains.
Fake Telegram and agent service; nothing leaves this process. Run: .venv/bin/python api-py/tests/staff_wiring_test.py"""
import asyncio, base64, datetime, json, os, re, sys, types
from pathlib import Path
sys.path.insert(0, os.environ.get('PV_SRV', str(Path(__file__).parents[1])))
import staff_wiring as SW
from mongomock_motor import AsyncMongoMockClient

TOKEN = '123456789:AAtestTOKENtestTOKENtestTOKENtestTOK'
class Resp:
    def __init__(self, code, o): self.status_code, self.body = code, json.dumps(o).encode()
class Req:
    def __init__(self, data=None, headers=None): self.data, self.headers = data, headers or {}

def make_A():
    reports, feed = [], []
    async def jbody(req, lim=8192): return req.data
    async def execution_report(T, bot, typ, task=None, attempt=None, text=''): reports.append((bot, typ, text))
    async def iss_event(bot, typ, text, T): feed.append(text)
    async def sb_telegram_request(wire, conv, msg, ch=None):
        if msg.text == 'builder fixture' and conv.get('paired_by'):
            return 'Created and approved Palverse issue #42.'
        if msg.text.startswith('website fixture'):  # a Website Builder staff with a brain: its session gets the website tool
            msg.website, msg.files = {'intro': 'WB intro'}, [{'name': 'a1.webp', 'data': 'eA=='}]
        if msg.text.startswith('website direct'):  # free hire: the session edits copies of the websites itself
            msg.website, msg.files = {'intro': 'WB direct', 'direct': True, 'sites': ['northwind-com-vwae']}, []
    async def sb_brain_reply(wire, ctx, reply): return reply + ' [filed]'
    bots = [{'id': 'alex', 'name': 'Alex', 'tenant': 'palverse'}, {'id': 'iris', 'name': 'Iris', 'tenant': 'palverse'}, {'id': 'zed', 'name': 'Zed', 'tenant': 'other'}]
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=Resp, jbody=jbody, OWNER_EMAIL='owner@pv.io', ORIGINS=('https://palverse.io',),
                              enc_key=lambda s: 'enc:' + base64.b64encode(s.encode()).decode(), dec_key=lambda s: base64.b64decode(s[4:]).decode(),
                              execution_report=execution_report, iss_event=iss_event, sb_telegram_request=sb_telegram_request, sb_brain_reply=sb_brain_reply,
                              BOTS=bots, BOT_T={b['id']: b['tenant'] for b in bots},
                              tbots=lambda T: [b for b in bots if b['tenant'] == T], SBCFG={'url': 'x', 'token': 't'}, SEC='/nonexistent')
    return A, reports, feed

SKILLS = {'permissions': [{'id': 'shell', 'label': 'Shell', 'summary': 'a shell on the agent host', 'risk': 'high', 'help': ''}],
          'skills': [{'id': 'remote-chrome', 'label': 'Chrome', 'summary': 'the remote Chrome', 'grants': [], 'hooks': ['browse_url', 'screenshot'], 'agent_only': False},
                     {'id': 'email', 'label': 'Email', 'summary': 'its own mailbox', 'grants': ['mail'], 'hooks': [], 'agent_only': True}], 'invalid': {}}
TG = []  # (method, params) the fake Telegram received
def fake_tg(token, method, params=None, timeout=20, *, upload=None):
    assert token == TOKEN, 'wrong token used'
    TG.append((method, (params or {}) | ({'upload': upload} if upload else {})))
    if method == 'getMe': return {'id': int(token.split(':')[0]), 'is_bot': True, 'username': 'alex_pv_bot', 'first_name': 'Alex'}
    return True
SW.tg_call = fake_tg
SW.NOTICE_DELAY = 0  # setting-change notices go out right after a save, before the next message (not in the middle of a check)
FOOT = re.compile(r'\n\n🧠 [^\n]*$')  # optional brain, run time and tokens (reply_footer)
sent = lambda: [FOOT.sub('', p['text']) for m, p in TG if m == 'sendMessage']
sent_raw = lambda: [p['text'] for m, p in TG if m == 'sendMessage']

async def settle():
    for _ in range(100):
        if not SW.RUNS: break
        await asyncio.sleep(0.02)
    await asyncio.sleep(0.05)

async def main():
    A, reports, feed = make_A(); await SW.ensure_indexes(A)
    await A.db.system_settings.insert_one({'_id': 'limits', 'cloud_brains': 20})  # several pool brains in one workspace (System Settings)
    api = lambda path, method='GET', body=None, email='owner@pv.io', role='owner', T='palverse': SW.api(A, Req(body), SW.BASE + path, method, email, T, role)
    data = lambda r: json.loads(r.body)
    from unittest.mock import AsyncMock, patch
    with patch.object(SW, 'skills_catalog', AsyncMock(return_value=None)):
        assert await SW.auto_skills(A, 'regular-staff') == {'shell'}
    # permissions and staff scoping
    assert (await api('', role='member', email='m@x.io')).status_code == 403
    assert (await api('/zed')).status_code == 404  # staff of another workspace
    overview = data(await api('', email='admin@x.io', role='admin'))
    assert {b['type']: b['allowed'] for b in overview['brains']} == {'claude_code': True, 'codex': True, 'fireworks': False, 'api': True}  # every workspace has its own brain pool; Fireworks takes an API key: the platform owner only
    # attach the Telegram bot: webhook with a secret, first link code right away, token never returned
    assert (await api('/alex/channel', 'PUT', {'type': 'telegram_bot', 'token': 'nope'})).status_code == 400
    with patch.object(A, 'enc_key', return_value=None):
        assert (await api('/alex/channel', 'PUT', {'type': 'telegram_bot', 'token': TOKEN})).status_code == 503
        assert not any(m == 'setWebhook' for m, _ in TG)
    r = await api('/alex/channel', 'PUT', {'type': 'telegram_bot', 'token': TOKEN}); w = data(r)
    assert r.status_code == 200 and w['channel']['bot_username'] == 'alex_pv_bot' and w['channel']['mode'] == 'webhook' and w['pair_code']
    assert TOKEN not in r.body.decode() and 'token_enc' not in r.body.decode()
    hook = next(p for m, p in TG if m == 'setWebhook'); secret = hook['secret_token']
    wire = await A.db.staff_wiring.find_one({'staff': 'alex'}); assert hook['url'] == f'https://palverse.io/api/hooks/telegram_bot/{wire["id"]}'
    # the same bot cannot drive a second staff
    assert (await api('/iris/channel', 'PUT', {'type': 'telegram_bot', 'token': TOKEN})).status_code == 409
    # webhook authentication
    path = f'/api/hooks/telegram_bot/{wire["id"]}'
    upd = lambda text, chat=555: {'update_id': 1, 'message': {'text': text, 'chat': {'id': chat, 'type': 'private'}, 'from': {'id': 7, 'first_name': 'Sam'}}}
    assert (await SW.hook(A, Req(upd('hi'), {}), path)).status_code == 401
    assert (await SW.hook(A, Req(upd('hi'), {'x-telegram-bot-api-secret-token': 'wrong'}), path)).status_code == 401
    good = {'x-telegram-bot-api-secret-token': secret}
    send = lambda text, chat=555: SW.hook(A, Req(upd(text, chat), good), path)
    # unpaired chats are refused; a wrong code too; the right code links the chat once
    assert (await send('hello')).status_code == 200; await settle(); assert 'private' in sent()[-1]
    await send('/start 0000'); await settle(); assert 'wrong or expired' in sent()[-1]
    await send('/start ' + w['pair_code']); await settle(); assert sent()[-1].startswith('✅ Linked') and feed
    assert (await A.db.staff_convos.find_one({'wid': wire['id'], 'chat_id': '555'}))['paired_by'] == A.OWNER_EMAIL
    await send('/start ' + w['pair_code'], chat=556); await settle(); assert 'wrong or expired' in sent()[-1]  # single use
    # issue results reach the linked chat only, and only for this workspace's wiring
    assert await SW.tell(A, wire['id'], 555, wire['tenant_id'], 'Issue #42: Done and published') and sent()[-1] == 'Issue #42: Done and published'
    n = len(sent())
    assert not await SW.tell(A, wire['id'], 999, wire['tenant_id'], 'x') and not await SW.tell(A, wire['id'], 555, 'other-tenant', 'x')
    assert len(sent()) == n
    # no brain yet
    await send('do something'); await settle(); assert 'no brain' in sent()[-1]
    # Telegram images: the largest photo size, or an image sent as a file; text-only staff say so (quiet for album parts)
    ph = lambda **m: {'update_id': 2, 'message': {'chat': {'id': 555, 'type': 'private'}, 'from': {'id': 7, 'first_name': 'Sam'}, 'message_id': 9, **m}}
    tg = SW.CHANNELS['telegram_bot']
    m = tg.parse(ph(photo=[{'file_id': 'small'}, {'file_id': 'big'}], caption='like this', media_group_id='g1'))
    assert m.photos == ['big'] and m.text == 'like this' and m.group == 'g1'
    assert tg.parse(ph(document={'file_id': 'doc', 'mime_type': 'image/png'})).photos == ['doc']
    assert tg.parse(ph(document={'file_id': 'pdf', 'mime_type': 'application/pdf', 'file_name': 'a.pdf'})).docs == [{'id': 'pdf', 'name': 'a.pdf', 'mime': 'application/pdf', 'size': 0}]  # files reach the agent's inbox
    await SW.hook(A, Req(ph(photo=[{'file_id': 'big'}]), good), path); await settle(); assert 'reads text only' in sent()[-1]
    n = len(sent()); await SW.hook(A, Req(ph(photo=[{'file_id': 'big'}], media_group_id='g2'), good), path); await settle(); assert len(sent()) == n
    # a brain configured on the agent itself (outside a pool) needs the platform owner
    assert (await api('/alex/brain', 'PUT', {'type': 'claude_code'}, email='admin@x.io', role='admin')).status_code == 403
    for retired in ('echo', 'webhook'):
        await A.db.staff_wiring.update_one({'staff': 'alex'}, {'$set': {'brain': {'type': retired, 'secret_enc': 'retired'}}})
        assert data(await api('/alex'))['brain'] is None
        assert (await api('/alex/brain', 'PUT', {'type': retired})).status_code == 400
        await SW.ensure_indexes(A)
        assert 'brain' not in await A.db.staff_wiring.find_one({'staff': 'alex'})
    # Claude Code brain over a fake agent service: new session, then resume; /new forgets it
    calls = []
    failed_profiles = set()
    unavailable_profiles = set()
    device_result = {'status': 'waiting', 'code': 'ABCD-12345'}
    async def remote(A_, method, p, body=None, timeout=60):
        calls.append((method, p, body))
        if p.startswith('/codex-login/'):
            return (202, {'status': 'starting'}) if method == 'POST' else (200, device_result)
        if p.startswith('/brain-turns/'):
            if method == 'POST':
                if body.get('profile') in unavailable_profiles:
                    return 503, {'error': 'agent host is unreachable right now'}
                if body.get('profile') in failed_profiles or body.get('token') == 'invalid-replacement':
                    return 409, {'error': 'Connection refused'}
                return 202, {'status': 'running'}
            if method == 'GET':
                prompt = next(b['prompt'] for m, path, b in reversed(calls) if m == 'POST' and path == p)
                reply = '<invoke name="Bash"><parameter name="command">sample</parameter></invoke>' if 'inspect host fixture' in prompt else 'Brain reply'
                body = next(b for m, path, b in reversed(calls) if m == 'POST' and path == p)
                screenshot = {'screenshot': base64.b64encode(b'\x89PNG\r\n\x1a\nfixture').decode()} if body.get('browse_url') else {}
                usage = {'usage': {'input_tokens': 1200, 'output_tokens': 34}} if body.get('type') == 'codex' else {}  # Codex reports its tokens
                return 200, {'status': 'done', 'reply': reply, **screenshot, **usage}
            return 200, {'ok': True}
        if p.startswith('/agent/'):  # AGENT.md on the agent host
            return 200, {'text': body['text'] if body else 'Reply in Vietnamese.', 'versions': [{'id': '1795940000000', 'by': 'the agent'}]}
        if p == '/skills': return 200, SKILLS  # the agent host's catalog (skills deployed from the repo's skills/)
        if method == 'POST' and p == '/claude': return 202, {'id': 'ra_0123456789ab'}
        if method == 'POST' and p.endswith('/message'): return 202, {'id': 'ra_0123456789ab'}
        if method == 'GET': return 200, {'session': {'status': 'idle'}, 'events': [{'kind': 'text', 'text': 'x'}, {'kind': 'result', 'text': f'done #{len(calls)}\n[[send: images/pic.jpg]]\n[[send: audio/v.mp3]]', 'usage': {'input_tokens': 12, 'cache_creation_input_tokens': 1000, 'cache_read_input_tokens': 20000, 'output_tokens': 345}}], 'next': 2,
                                         'screenshot': base64.b64encode(b'\x89PNG\r\n\x1a\nfixture').decode(),  # last screenshot Claude took
                                         'files': [{'name': 'pic.jpg', 'data': base64.b64encode(b'JPEGFIX').decode()}, {'name': 'v.mp3', 'data': base64.b64encode(b'MP3FIX').decode()}]}
        return 200, {'ok': True}
    import remote_agents as RAG; RAG.remote = remote
    await A.db.staff_wiring.update_one({'staff': 'alex'}, {'$set': {'brain': {'type': 'claude_code', 'model': 'sonnet'}}})
    real_run = SW.ClaudeCode.run
    async def fast_run(self, A_, ctx): ctx['poll_s'] = 0; return await real_run(self, A_, ctx)
    SW.ClaudeCode.run = fast_run
    await send('open vnexpress'); await settle()
    assert calls[0][1] == '/claude' and 'You are Alex' in calls[0][2]['prompt'] and calls[0][2]['model'] == 'sonnet' and calls[0][2]['tenant'] == 'palverse'
    assert sent()[-1].startswith('done #')
    await send('and the next one'); await settle()
    assert any(p == '/claude/ra_0123456789ab/message' and b['prompt'] == '[Sam · owner] and the next one' for _, p, b in calls if b)
    # the chat keeps its own log: a new session (e.g. after a brain change) starts with the earlier conversation
    log = (await A.db.staff_convos.find_one({'chat_id': '555'}))['log']
    assert [x['r'] for x in log][-4:] == ['user', 'assistant', 'user', 'assistant'] and 'and the next one' in log[-2]['t']
    await A.db.staff_convos.update_one({'chat_id': '555'}, {'$set': {'state': {}}})  # what a brain change does
    await send('remember?'); await settle()
    new_session = [b for m, p_, b in calls if m == 'POST' and p_ == '/claude'][-1]
    assert 'Earlier in this chat' in new_session['prompt'] and 'and the next one' in new_session['prompt']
    await send('/new'); await settle(); assert 'New conversation' in sent()[-1]
    conv = await A.db.staff_convos.find_one({'chat_id': '555'}); assert 'session' not in conv['state'] and 'log' not in conv
    await send('/status'); await settle(); assert 'Claude Code' in sent()[-1] and 'sonnet' in sent()[-1]
    # /stop cancels a long run
    async def slow(self, A_, ctx): await asyncio.sleep(30)
    async def no_stop(self, A_, ctx): return False
    SW.ClaudeCode.run, SW.ClaudeCode.stop = slow, no_stop
    await send('long job'); await asyncio.sleep(0.1)
    await send('another'); await asyncio.sleep(0.1); assert 'Still working' in sent()[-1]
    await send('/stop'); await settle(); assert '⏹ Stopped.' in sent() and reports[-1][1] == 'task_failed'
    SW.ClaudeCode.run = fast_run  # Claude Code sessions poll without delay in tests
    fast_cli = SW.CLIBrain.run
    async def cli_turn(self, A_, ctx):
        ctx['poll_s'] = 0
        return await fast_cli(self, A_, ctx)
    SW.CLIBrain.run = cli_turn
    for provider in ('claude_code', 'codex'):
        assert (await api('/alex/brain', 'PUT', {'type': provider, 'auth': 'token'})).status_code == 400
        r = await api('/alex/brain', 'PUT', {'type': provider, 'auth': 'token', 'token': 'unit-test-key'})
        assert r.status_code == 200 and data(r)['brain']['auth'] == 'token'
        assert 'unit-test-key' not in r.body.decode() and 'token_enc' not in r.body.decode()
        assert (await A.db.staff_wiring.find_one({'staff': 'alex'}))['brain']['token_enc'].startswith('enc:')
        assert (await api('/alex/brain', 'PUT', {'type': provider, 'auth': 'token'})).status_code == 200
        await send('first turn'); await settle()
        await send('second turn'); await settle()
        if provider == 'claude_code':  # Claude Code runs a resumable session (tools, timeline); the key goes with every turn
            start = [b for m, p, b in calls if m == 'POST' and p == '/claude'][-1]
            assert 'first turn' in start['prompt'] and start['token'] == 'unit-test-key'
            assert start['brain'] == {'profile': None, 'auth': 'token', 'tools': ['shell'], 'name': ''}  # Shell: always on (2026-12-09)
            follow = [b for m, p, b in calls if m == 'POST' and p.endswith('/message')][-1]
            assert follow['prompt'].endswith('] second turn') and follow['token'] == 'unit-test-key', (follow, [(m, p) for m, p, b in calls][-6:])
            assert sent()[-1].startswith('done #')
        else:  # Codex keeps the one-shot brain turn
            jobs = [b for m, p, b in calls if m == 'POST' and p.startswith('/brain-turns/')]
            assert 'first turn' in jobs[-1]['prompt'] and jobs[-1]['token'] == 'unit-test-key'
            assert sent_raw()[-1] == 'Brain reply'
            assert data(await api(''))['reply_footer'] is False
            await send('/footer'); await settle(); assert 'are off' in sent()[-1]
            await send('/footer off'); await settle()
            await send('no details'); await settle()
            assert sent_raw()[-1] == 'Brain reply'
            assert data(await api(''))['reply_footer'] is False
            assert data(await api('', email='admin@x.io', role='admin'))['reply_footer'] is False
            assert (await api('/_/reply-footer', 'PUT', {'enabled': 'false'})).status_code == 400
            other = {'tenant': 'palverse', 'email': A.OWNER_EMAIL, 'wire': {**wire, 'staff': 'iris', 'id': 'another'}, 'user': {'id': 7}}
            assert not await SW.footer_enabled(A, other)
            await send('/footer invalid'); await settle()
            await send('/footer'); await settle(); assert 'are off' in sent()[-1]
            assert data(await api('/_/reply-footer', 'PUT', {'enabled': True}))['reply_footer']
            await send('/footer'); await settle(); assert 'are on' in sent()[-1]
            await api('/_/reply-footer', 'PUT', {'enabled': False})
            await send('/footer on'); await settle()
            await send('details again'); await settle()
            assert sent()[-1] == 'Brain reply' and sent_raw()[-1].endswith(' · Input tokens: 1,200 · Output tokens: 34'), sent_raw()[-1]
            assert await SW.footer_enabled(A, other)
            assert not await SW.footer_enabled(A, {**other, 'email': None, 'user': {'id': 8}})
            assert not await SW.footer_enabled(A, {**other, 'tenant': 'another'})
        assert (await api('/alex/brain', 'PUT', {'type': provider, 'auth': 'login'})).status_code == 200
        assert 'token_enc' not in (await A.db.staff_wiring.find_one({'staff': 'alex'}))['brain']
        reply = data(await api('/alex/test', 'POST', {'text': 'yo'}))['reply']
        if provider == 'claude_code':
            assert reply.startswith('done #')
            start = [b for m, p, b in calls if m == 'POST' and p == '/claude'][-1]
            assert start['brain']['auth'] == 'login' and 'token' not in start
        else:
            assert reply == 'Brain reply' and [b for m, p, b in calls if m == 'POST' and p.startswith('/brain-turns/')][-1]['token'] == ''
        assert data(await api('/alex/brain', 'DELETE'))['brain'] is None
    pool = '/_/brain-pool'
    assert (await api(pool, 'POST', {'name': 'Retired method', 'type': 'claude_code', 'auth': 'setup_token'})).status_code == 400
    specs = [('claude_code', 'credentials_file'), ('claude_code', 'credentials_file'),
             ('codex', 'login'), ('codex', 'token'), ('codex', 'token')]
    instances = []
    for number, (provider, auth) in enumerate(specs, 1):
        r = await api(pool, 'POST', {'name': f'Instance {number}', 'type': provider, 'auth': auth,
                                     **({'token': 'pool-test-key'} if auth == 'token' else {})})
        assert r.status_code == 201 and 'pool-test-key' not in r.body.decode()
        instances.append(data(r)['id'])
    assert len(set(instances)) == 5 and len(data(await api(''))['pool']) == 5
    candidate = r'{"claudeAiOauth":{"accessToken":"test\_credential"}}'
    assert SW.normalize_claude_credentials(r'{"token":"literal\\_underscore"}') == r'{"token":"literal\\_underscore"}'
    verify_path = pool + '/' + instances[0] + '/verify'
    assert (await api('/alex/brain', 'PUT', {'id': instances[0]})).status_code == 409
    assert (await api(verify_path, 'POST', {'credential': candidate}, email='admin@x.io', role='admin', T='other')).status_code == 404  # another workspace's brain
    for ident in instances:
        body = {'credential': candidate} if ident == instances[0] else {}
        verified = await api(pool + '/' + ident + '/verify', 'POST', body)
        assert verified.status_code == 200 and data(verified)['verified_at']
        assert 'test_credential' not in verified.body.decode()
    record = await A.db.staff_brains.find_one({'id': instances[0]})
    assert 'credential' not in record and record['verified_by_environment']['hosted']
    await A.db.staff_brains.update_one({'id': instances[0]}, {'$unset': {'verified_by_environment': ''}, '$set': {'verified_at': 123}})
    A.ORIGINS = ('http://localhost:8080',)
    assert (await api(verify_path, 'POST', {'credential': candidate})).status_code == 200
    assert next(b for b in data(await api(''))['pool'] if b['id'] == instances[0])['verified_at']
    A.ORIGINS = ('https://palverse.io',)
    assert next(b for b in data(await api(''))['pool'] if b['id'] == instances[0])['verified_at'] is None
    assert (await api('/alex/brain', 'PUT', {'id': instances[0]})).status_code == 409
    assert data(await api(verify_path, 'POST', {}))['status'] == 'working'
    assert data(await api(verify_path, 'POST', {}))['credentials_saved']
    assert any(b.get('credential') == candidate.replace(r'\_', '_') for m, p, b in calls if m == 'POST' and p.startswith('/brain-turns/'))

    assert data(await api('', T='other'))['pool'] == []  # the platform owner sees only the pool of the workspace it is in
    assert not data(await api('', email='admin@x.io', role='admin', T='other'))['pool']
    assert (await api(pool, 'POST', {}, email='admin@x.io', role='admin')).status_code == 400
    # a workspace admin adds a brain to its own pool, sees only that pool, and cannot reach or assign the Palverse brains
    own = data(await api(pool, 'POST', {'name': 'Other brain', 'type': 'codex', 'auth': 'login'}, email='admin@x.io', role='admin', T='other'))
    assert [b['id'] for b in data(await api('', email='admin@x.io', role='admin', T='other'))['pool']] == [own['id']]
    assert (await A.db.staff_brains.find_one({'id': own['id']}))['tenant_id'] == 'other'
    assert (await api('/zed/brain', 'PUT', {'id': instances[0]}, email='admin@x.io', role='admin', T='other')).status_code == 404
    assert (await api(pool + '/' + instances[0], 'PUT', {'name': 'x'}, email='admin@x.io', role='admin', T='other')).status_code == 404
    assert (await api(pool + '/' + instances[0], 'DELETE', email='admin@x.io', role='admin', T='other')).status_code == 404
    assert [b['id'] for b in data(await api('', T='other'))['pool']] == [own['id']]  # the platform owner, too, sees only this workspace's pool
    assert data(await api(pool + '/' + own['id'], 'DELETE', email='admin@x.io', role='admin', T='other'))['ok']
    assert data(await api('/alex/brain', 'PUT', {'id': instances[0]}))['brain']['name'] == 'Instance 1'
    assert data(await api('/zed/brain', 'PUT', {'id': instances[0]}, T='other'))['brain']['tools'] == []
    # a brain an agent here already uses is in this workspace's pool, so its other agents can be given it too
    seen = {b['id']: b for b in data(await api('', email='admin@x.io', role='admin', T='other'))['pool']}
    assert instances[0] in seen and seen[instances[0]]['shared_from']
    instance_path = pool + '/' + instances[0]
    assert (await api('/alex/brain', 'PUT', {'id': instances[0], 'tools': ['Bash']})).status_code == 400
    assert data(await api('/alex/brain', 'PUT', {'id': instances[0], 'tools': ['remote-chrome']}))['brain']['tools'] == ['remote-chrome']
    assert data(await api('/zed', T='other'))['brain']['tools'] == []
    # skills come from the agent host's catalog; email gets a per-turn token for this staff's mailbox only
    overview = data(await api(''))
    assert {x['id'] for x in overview['tools']['skills']} == {'remote-chrome', 'email'}, overview['tools']['skills']
    assert overview['tools']['permissions'] == []  # Shell is always on: not offered
    assert data(await api('', email='admin@x.io', role='admin'))['tools']['permissions'] == []
    SW.CUSTOMER_TOOLS = False; assert 'tools' not in data(await api('', email='admin@x.io', role='admin')); SW.CUSTOMER_TOOLS = True
    assert (await api('/alex/brain', 'PUT', {'id': instances[0], 'tools': ['email', 'nope']})).status_code == 400
    assert data(await api('/alex/brain', 'PUT', {'id': instances[0], 'tools': ['email']}))['brain']['tools'] == ['email']
    await send('check my inbox'); await settle()  # a tools change starts a fresh session
    start = [b for m, p, b in calls if m == 'POST' and p == '/claude'][-1]
    tok = start['skill_env']['PALVERSE_TOKEN_MAIL']
    assert start['brain']['tools'] == ['email', 'shell'] and start['skill_env']['PALVERSE_API'] == 'https://palverse.io' and 'its own mailbox' in start['prompt']
    await send('and reply to the first one'); await settle()  # every turn gets a fresh token
    tok2 = [b for m, p, b in calls if m == 'POST' and p.endswith('/message')][-1]['skill_env']['PALVERSE_TOKEN_MAIL']
    assert tok2 != tok
    bearer = lambda t: Req(None, {'authorization': 'Bearer ' + t})
    assert await SW.skill_token_auth(A, bearer(tok), 'mail') == ('bot', 'alex', 'palverse')
    assert await SW.skill_token_auth(A, bearer(tok), 'chat') is None and await SW.skill_token_auth(A, bearer('pvs_wrong'), 'mail') is None
    assert tok not in json.dumps([d async for d in A.db.skill_tokens.find({}, {'_id': 0})], default=str)  # stored as a hash only
    await A.db.skill_tokens.update_many({}, {'$set': {'expire_at': datetime.datetime(2000, 1, 1)}})
    assert await SW.skill_token_auth(A, bearer(tok2), 'mail') is None  # expired
    assert data(await api('/alex/brain', 'PUT', {'id': instances[0], 'tools': ['remote-chrome']}))['brain']['tools'] == ['remote-chrome']
    # tools are set on the agent (PUT /<staff>/tools), not on the brain: the same instance keeps other agents' tools
    assert data(await api('/alex/tools', 'PUT', {'tools': ['email', 'remote-chrome']}))['brain']['tools'] == ['email', 'remote-chrome']
    assert data(await api('/zed', T='other'))['brain']['tools'] == [] and (await A.db.staff_brains.find_one({'id': instances[0]})).get('tools', []) == []
    assert (await api('/alex/tools', 'PUT', {'tools': ['nope']})).status_code == 400
    # workspace admins give their own staff tools; Shell follows PV_CUSTOMER_SHELL, and what the platform owner gave is kept
    assert data(await api('/alex/tools', 'PUT', {'tools': ['email']}, email='admin@x.io', role='admin'))['brain']['tools'] == ['email']
    # Shell is always on for every agent (added each turn): never stored, never refused
    assert data(await api('/alex/tools', 'PUT', {'tools': ['email', 'shell']}, email='admin@x.io', role='admin'))['brain']['tools'] == ['email']
    SW.CUSTOMER_TOOLS = False
    assert (await api('/alex/tools', 'PUT', {'tools': ['email', 'shell', 'remote-chrome']}, email='admin@x.io', role='admin')).status_code == 403
    SW.CUSTOMER_TOOLS = True
    assert data(await api('/alex/tools', 'PUT', {'tools': ['shell']}, email='admin@x.io', role='admin'))['brain']['tools'] == []
    assert (await api('/iris/tools', 'PUT', {'tools': ['email']})).status_code == 409  # no Claude Code brain on Iris yet
    assert data(await api('/alex/tools', 'PUT', {'tools': ['remote-chrome']}))['brain']['tools'] == ['remote-chrome']
    assert next(b for b in data(await api(''))['pool'] if b['id'] == instances[0])['assigned_count'] == 2
    await send('Screenshot example.com'); await settle()
    turn = [b for m, p, b in calls if m == 'POST' and (p == '/claude' or p.endswith('/message'))][-1]  # same instance: the session goes on, Remote Chrome on
    assert turn['brain'] == {'profile': instances[0], 'auth': 'credentials_file', 'tools': ['remote-chrome', 'shell'], 'name': 'Instance 1'}
    assert any(method == 'sendPhoto' and params['upload'].endswith(b'fixture') for method, params in TG)
    assert any(m == 'sendPhoto' and p['upload'] == ('photo', 'pic.jpg', 'image/jpeg', b'JPEGFIX') for m, p in TG)  # files from [[send: path]]
    assert any(m == 'sendAudio' and p['upload'] == ('audio', 'v.mp3', 'audio/mpeg', b'MP3FIX') for m, p in TG)
    assert '[[send' not in sent()[-1] and sent()[-1].startswith('done #')
    assert re.search(r'\n\n🧠 Instance 1 · ⏱ \d+s · Input tokens: 21,012 · Output tokens: 345$', sent_raw()[-1]), sent_raw()[-1]  # the footer
    # a session that starts afresh for any reason says so in the chat (here: its chats were reset, as when the brain changes)
    await SW.reset_chats(A, {'wid': (await SW.W(A).find_one({'staff': 'alex', 'tenant_id': 'palverse'}))['id']}, "the agent's brain changed")
    news0 = len([1 for m, p, b in calls if m == 'POST' and p == '/claude'])
    await send('hello after the reset'); await settle()
    assert len([1 for m, p, b in calls if m == 'POST' and p == '/claude']) == news0 + 1
    assert sent()[-1].startswith("🔄 New conversation: the agent's brain changed, so I started fresh") and '\n\ndone #' in sent()[-1]
    await send('and once more'); await settle(); assert not sent()[-1].startswith('🔄')  # said once
    # settings saved in a row are told once, in every chat linked to the agent; a save that changes nothing tells nothing
    for n in SW._NOTICES.values(): n['task'].cancel()  # earlier saves in this test (brains, tools) are still waiting their 30 s
    SW._NOTICES.clear(); SW.NOTICE_DELAY = 0.05
    wid = (await SW.W(A).find_one({'staff': 'alex', 'tenant_id': 'palverse'}))['id']
    await SW.C(A).insert_one({'wid': wid, 'chat_id': '777', 'state': {}})
    chats = sorted({str(c['chat_id']) async for c in SW.C(A).find({'wid': wid})})
    n0 = len(TG)
    await api('/alex/tools', 'PUT', {'tools': ['email', 'remote-chrome']}); await api('/alex/tools', 'PUT', {'tools': ['email']})
    await asyncio.sleep(0.2)
    notes = [p for m, p in TG[n0:] if m == 'sendMessage']
    assert sorted(str(p['chat_id']) for p in notes) == chats and len(chats) >= 2, notes
    assert all(p['text'] == '⚙️ Settings changed:\n➕ Added Email\n➖ Removed Chrome' for p in notes), notes
    n0 = len(TG)
    await api('/alex/tools', 'PUT', {'tools': ['email']})  # no change
    await asyncio.sleep(0.2); assert [m for m, p in TG[n0:] if m == 'sendMessage'] == []
    # removed and added again before the notice went out: only the net change is told (here: Email removed, Chrome added)
    await api('/alex/tools', 'PUT', {'tools': []}); await api('/alex/tools', 'PUT', {'tools': ['remote-chrome']})
    await asyncio.sleep(0.2)
    notes = [p['text'] for m, p in TG[n0:] if m == 'sendMessage']
    assert notes and all(x == '⚙️ Settings changed:\n➖ Removed Email\n➕ Added Chrome' for x in notes), notes
    n0 = len(TG); await api('/alex/tools', 'PUT', {'tools': []}); await api('/alex/tools', 'PUT', {'tools': ['remote-chrome']})
    await asyncio.sleep(0.2); assert [m for m, p in TG[n0:] if m == 'sendMessage'] == []  # undone within the wait: nothing at all
    # tools are ['remote-chrome'] again, as the tests below expect
    SW.NOTICE_DELAY = 3600  # the saves below are not about notices: theirs stay queued
    await SW.C(A).delete_one({'wid': wid, 'chat_id': '777'})
    assert SW.reset_reason('r1:agent-ws1', 'r1:agent-ws1:box') == 'this agent now runs in a sandbox'
    # tools change inside the same session: no new /claude, the agent is told, and the host gets the tool list for this turn
    news = len([1 for m, p, b in calls if m == 'POST' and p == '/claude'])
    assert data(await api('/alex/tools', 'PUT', {'tools': ['email', 'remote-chrome']}))['brain']['tools'] == ['email', 'remote-chrome']
    await send('check the inbox'); await settle()
    assert len([1 for m, p, b in calls if m == 'POST' and p == '/claude']) == news
    msg = [b for m, p, b in calls if m == 'POST' and p.endswith('/message')][-1]
    assert 'Added skills: email' in msg['prompt'] and msg['brain']['tools'] == ['email', 'remote-chrome', 'shell'] and msg['brain']['profile'] == instances[0]
    assert (msg['show'], msg['show_who']) == ('check the inbox', 'Sam')  # Chat and Sessions show the person's words, not the notes
    assert not sent()[-1].startswith('🔄')  # nothing reset: no note in the chat
    await send('and again'); await settle()
    assert 'settings changed' not in [b for m, p, b in calls if m == 'POST' and p.endswith('/message')][-1]['prompt']  # said once
    assert data(await api('/alex/tools', 'PUT', {'tools': ['remote-chrome']}))['brain']['tools'] == ['remote-chrome']  # as before, for the tests below
    # MCP servers from the workspace pool: unknown ids are refused; the agent's choice survives and is shown
    assert (await api('/alex/mcp', 'PUT', {'ids': ['mcp_000000000000']})).status_code == 400
    await A.db.mcp_servers.insert_one({'id': 'mcp_aaaaaaaaaaaa', 'tenant_id': 'palverse', 'name': 'kymo', 'url': 'https://brain.example/mcp', 'auth': 'none', 'status': 'ready'})
    assert (await api('/alex/mcp', 'PUT', {'ids': ['mcp_aaaaaaaaaaaa']}, T='other')).status_code in (400, 404)
    w_mcp = data(await api('/alex/mcp', 'PUT', {'ids': ['mcp_aaaaaaaaaaaa']}))
    assert w_mcp['brain']['mcp'] == ['mcp_aaaaaaaaaaaa'], w_mcp
    await send('use kymo'); await settle()
    start = [b for m, p, b in calls if m == 'POST' and p in ('/claude',) or p.endswith('/message')][-1]
    assert start.get('mcp_servers') == {'kymo': {'url': 'https://brain.example/mcp'}}, start.get('mcp_servers')
    data(await api('/alex/mcp', 'PUT', {'ids': []}))
    # a skill whose instructions changed (a deploy) is named in the next message so the agent reads it again
    SKILLS['skills'][0]['version'] = 'v1'; SW._skills.update(at=0)
    await send('first with versions'); await settle()
    SKILLS['skills'][0]['version'] = 'v2'; SW._skills.update(at=0)
    await send('after a deploy'); await settle()
    msgs = [b for m, p, b in calls if m == 'POST' and p.endswith('/message')]
    assert 'were updated since you last read them: remote-chrome' in msgs[-1]['prompt'], msgs[-1]['prompt']
    await send('no change'); await settle()
    assert 'were updated' not in [b for m, p, b in calls if m == 'POST' and p.endswith('/message')][-1]['prompt']
    # images sent to an agent go to its workspace inbox/ with a note in the prompt (album parts wait for the captioned one)
    SW.tg_file = lambda token, fid: b'RAW-' + fid.encode(); SW.ALBUM_WAIT = 0
    real_enc = getattr(A, '_img_encode', None); A._img_encode = lambda raw: ({'data': b'WEBP' + raw}, None)
    try:
        await SW.hook(A, Req(ph(photo=[{'file_id': 'ref1'}], caption='use this as reference'), good), path); await settle()
        last = [b for m, p, b in calls if m == 'POST' and p.startswith('/claude')][-1]
        assert [f['name'] for f in last['files']] == ['tg-9-1.webp'] and base64.b64decode(last['files'][0]['data']) == b'WEBPRAW-ref1', last
        assert 'use this as reference' in last['prompt'] and 'inbox/tg-9-1.webp' in last['prompt']
        n = len(calls)
        await SW.hook(A, Req(ph(photo=[{'file_id': 'a2'}], media_group_id='g9'), good), path); await settle(); assert len(calls) == n  # held
        await SW.hook(A, Req(ph(photo=[{'file_id': 'a1'}], caption='these two', media_group_id='g9'), good), path); await settle()
        last = [b for m, p, b in calls if m == 'POST' and p.startswith('/claude')][-1]
        assert [base64.b64decode(f['data']) for f in last['files']] == [b'WEBPRAW-a1', b'WEBPRAW-a2'] and 'these two' in last['prompt'], last
    finally: A._img_encode = real_enc
    # AGENT.md: owners/admins read, edit and restore it through Palverse; nobody else
    assert data(await api('/alex/instructions'))['text'] == 'Reply in Vietnamese.' and calls[-1][1] == '/agent/palverse/alex/instructions'
    assert data(await api('/alex/instructions', 'PUT', {'text': 'Be brief.'}))['text'] == 'Be brief.'
    assert calls[-1][2] == {'tenant': 'palverse', 'text': 'Be brief.', 'by': A.OWNER_EMAIL}
    assert (await api('/alex/instructions/1795940000000')).status_code == 200 and calls[-1][1].endswith('/instructions/1795940000000')
    assert (await api('/alex/instructions', email='member@x.io', role='member')).status_code == 403
    assert (await api('/zed/instructions')).status_code == 404  # another tenant's staff
    who = lambda uid: types.SimpleNamespace(user={'id': uid})
    linked = {'paired_by': 'admin@x.io', 'user': {'id': 7}}; w_ = {'tenant_id': 'palverse'}
    assert await SW.sender_role(A, w_, linked, who(7)) == 'member'  # admin@x.io is not an admin of this workspace (yet)
    await A.db.memberships.insert_one({'tenant_id': 'palverse', 'email': 'admin@x.io', 'status': 'active', 'role': 'admin'})
    assert await SW.sender_role(A, w_, linked, who(7)) == 'admin'
    assert await SW.sender_role(A, w_, linked, who(8)) == 'member'  # someone else in a group chat
    assert await SW.sender_role(A, w_, {'user': {'id': 7}}, who(7)) == 'member'  # linked without an owner/admin code
    run = data(await api(instance_path + '/run', 'POST', {'prompt': 'Inspect https://example.com/'}, T='other'))
    assert run['reply'].startswith('done #') and run['screenshot']  # Claude Code instances run sessions now
    assert (await api(instance_path + '/run', 'POST', {'prompt': 'hello'}, email='admin@x.io', role='admin', T='other')).status_code == 404  # not its pool

    assert data(await api('/iris/brain', 'PUT', {'id': instances[0]}))['brain']['tools'] == []
    assert data(await api('/iris/brain', 'PUT', {'id': instances[1]}))['brain']['name'] == 'Instance 2'
    assert (await api(pool + '/' + instances[0], 'DELETE')).status_code == 409
    assert data(await api('/alex/test', 'POST', {'text': 'profile check'}))['reply'].startswith('done #')
    job = [b for m, p, b in calls if m == 'POST' and p == '/claude'][-1]  # a session run as the instance, no key needed
    assert job['brain']['profile'] == instances[0] and job['brain']['auth'] == 'credentials_file' and 'token' not in job
    reconnected = data(await api(pool + '/' + instances[2] + '/verify', 'POST', {'auth': 'token', 'token': 'reconnect-test-key'}))
    assert reconnected['auth'] == 'token' and reconnected['status'] == 'working' and reconnected['credentials_saved']
    assert 'reconnect-test-key' not in str(reconnected)
    reconnect_path = pool + '/' + instances[2] + '/verify'
    unavailable_profiles.add(instances[2])
    assert (await api(reconnect_path, 'POST', {})).status_code == 503
    assert next(b for b in data(await api(''))['pool'] if b['id'] == instances[2])['status'] == 'working'
    unavailable_profiles.clear()
    assert (await api(reconnect_path, 'POST', {'auth': 'token', 'token': 'invalid-replacement'})).status_code == 409
    assert next(b for b in data(await api(''))['pool'] if b['id'] == instances[2])['status'] == 'working'
    failed_profiles.add(instances[2])
    assert (await api(reconnect_path, 'POST', {})).status_code == 409
    assert next(b for b in data(await api(''))['pool'] if b['id'] == instances[2])['status'] == 'failed'
    assert (await api('/alex/brain', 'PUT', {'id': instances[2]})).status_code == 409
    failed_profiles.clear()
    assert data(await api(reconnect_path, 'POST', {}))['status'] == 'working'
    device_path = pool + '/' + instances[2] + '/browser-login'
    assert (await api(device_path, 'POST', {}, email='admin@x.io', role='admin', T='other')).status_code == 404  # not its pool
    assert (await api(device_path, 'POST', {})).status_code == 202
    assert data(await api(device_path))['code'] == 'ABCD-12345'
    device_result.clear(); device_result['status'] = 'connected'
    assert data(await api(device_path))['status'] == 'connected'
    switched = next(b for b in data(await api(''))['pool'] if b['id'] == instances[2])
    assert switched['auth'] == 'login' and switched['status'] == 'unverified'
    assert data(await api(reconnect_path, 'POST', {}))['status'] == 'working'
    assert data(await api(instance_path, 'PUT', {'name': 'Shared Claude'}))['name'] == 'Shared Claude'
    assert data(await api('/alex/brain', 'PUT', {'id': instances[0], 'tools': []}))['brain']['tools'] == []
    await api('/zed/brain', 'DELETE', T='other')
    assert data(await api('/alex/brain', 'PUT', {'id': instances[2]}))['brain']['name'] == 'Instance 3'
    assert (await api(pool + '/' + instances[0], 'DELETE')).status_code == 200
    assert data(await api('/alex/brain', 'DELETE'))['brain'] is None
    await api('/alex/brain', 'PUT', {'id': instances[2]})
    SW.Codex.run = fast_run
    await send('start codex'); await settle()
    start = [b for m, p, b in calls if m == 'POST' and p == '/claude'][-1]
    assert start['brain']['type'] == 'codex' and start['agent'] == 'alex' and start['brain']['sandbox'], (start, sent()[-1])
    assert (await SW.agent_session(A, start['tenant'], 'alex'))['brain'] == start['brain']
    await send('resume codex'); await settle()
    follow = [b for m, p, b in calls if m == 'POST' and p.endswith('/message')][-1]
    assert follow['brain'] == start['brain'] and 'resume codex' in follow['prompt']
    await api('/alex/brain', 'PUT', {'type': 'codex', 'auth': 'login'})
    await send('inspect host fixture'); await settle()
    assert 'tool call instead of a usable reply' in sent()[-1] and '<invoke' not in sent()[-1]
    await api('/alex', 'PUT', {'enabled': False}); await send('anyone?'); await settle(); assert 'paused' in sent()[-1]
    # removing the channel deletes the webhook and the linked chats
    await api('/alex/channel', 'DELETE'); assert TG[-1][0] == 'deleteWebhook' and not await A.db.staff_convos.count_documents({})
    # a bot a local dev copy connected in the old polling mode moves to a webhook at start-up, keeping pending updates
    await A.db.staff_wiring.insert_one({'id': 'sw_00000000000000aa', 'tenant_id': 'mig', 'staff': 'mig', 'channel': {
        'type': 'telegram_bot', 'mode': 'polling', 'token_enc': A.enc_key(TOKEN), 'hook_hash': 'old', 'offset': 9}})
    await SW.webhooks_migrate(A)
    hook = TG[-1][1]; moved = (await A.db.staff_wiring.find_one({'id': 'sw_00000000000000aa'}))['channel']
    assert TG[-1][0] == 'setWebhook' and hook['url'] == 'https://palverse.io/api/hooks/telegram_bot/sw_00000000000000aa' and not hook['drop_pending_updates']
    assert moved['mode'] == 'webhook' and 'offset' not in moved and SW.TelegramBot().verify({'channel': moved}, {'x-telegram-bot-api-secret-token': hook['secret_token']})
    # a local dev copy (http origin) still points new bots at the public site
    A.ORIGINS = ('http://localhost:8080',); assert SW.hook_origin(A) == 'https://palverse.io'
    # a message over the agent host's 8,000 characters (many Palverse notes before a scheduled run) is split, never refused
    assert SW.split_prompt('I\n', 'short', []) == ('I\nshort', [])
    long = '\n'.join(f'note {i} ' + 'x' * 1400 for i in range(10)) + '\n[Automation] do the report'
    p, f = SW.split_prompt('I\n', long, [])
    assert len(p) <= 8000 and p.startswith('I\n[Palverse') and p.endswith('do the report') and len(f) == 1
    assert base64.b64decode(f[0]['data']).decode() + p.split('The rest follows.]\n', 1)[1] == long
    p, f = SW.split_prompt('', long, [{'name': 'a.webp', 'data': ''}] * 4)  # inbox full: the start is cut and the agent told
    assert len(p) <= 8000 and 'left out' in p and len(f) == 4
    print('staff_wiring_test ok')

asyncio.run(main())
