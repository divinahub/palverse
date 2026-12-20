"""Brains that keep failing are marked "Connection failed"; the Telegram owner lists and switches brains (/brains, /brain).
Fake Telegram and agent host; nothing leaves this process. Run: .venv/bin/python api-py/tests/brain_failover_test.py"""
import asyncio, base64, json, os, sys, types
from pathlib import Path
sys.path.insert(0, os.environ.get('PV_SRV', str(Path(__file__).parents[1])))
import staff_wiring as SW
import remote_agents as RAG
from mongomock_motor import AsyncMongoMockClient

TOKEN = '123456789:AAtestTOKENtestTOKENtestTOKENtestTOK'
TG = []
def fake_tg(token, method, params=None, timeout=20, *, upload=None):
    TG.append((method, params or {})); return True
SW.tg_call = fake_tg
sent = lambda: [p['text'] for m, p in TG if m == 'sendMessage']

class Resp:
    def __init__(self, code, o): self.status_code, self.body = code, json.dumps(o).encode()

async def remote(A, method, path, body=None, timeout=30):
    if path == '/skills': return 200, {'skills': [], 'permissions': []}
    return 404, {'error': 'not in this test'}
RAG.remote = remote

def make_A():
    async def jbody(req, lim=8192):
        b = b''
        async for c in req.stream(): b += c
        return json.loads(b) if b else None
    async def noop(*a, **k): pass
    bots = [{'id': 'alex', 'name': 'Alex', 'tenant': 'palverse'}, {'id': 'iris', 'name': 'Iris', 'tenant': 'palverse'},
            {'id': 'noah', 'name': 'Noah', 'tenant': 'palverse'}]
    return types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=Resp, jbody=jbody, OWNER_EMAIL='owner@pv.io', ORIGINS=('https://palverse.io',),
                                 enc_key=lambda s: 'enc:' + base64.b64encode(s.encode()).decode(), dec_key=lambda s: base64.b64decode(s[4:]).decode(),
                                 execution_report=noop, iss_event=noop, sb_telegram_request=lambda *a, **k: noop(), sb_brain_reply=None,
                                 BOTS=bots, BOT_T={b['id']: b['tenant'] for b in bots}, tbots=lambda T: [b for b in bots if b['tenant'] == T])

async def settle():
    for _ in range(200):
        if not SW.RUNS: break
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.6)  # setting-change notices go out after NOTICE_DELAY

def brain(ident, name, ok=True):
    return {'id': ident, 'tenant_id': 'palverse', 'name': name, 'type': 'claude_code', 'auth': 'login', 'model': '', 'revision': 'r' + ident,
            'tools': [], 'verified_by_environment': {'hosted': 1000}, **({} if ok else {'failed_by_environment': {'hosted': 2000}})}

async def main():
    A = make_A(); await SW.ensure_indexes(A)
    P = A.db.staff_brains
    MAIN, BACKUP, BROKEN = 'brain_' + 'a' * 32, 'brain_' + 'b' * 32, 'brain_' + 'c' * 32
    await P.insert_many([brain(MAIN, 'Main'), brain(BACKUP, 'Backup'), brain(BROKEN, 'Broken', ok=False)])
    ch = {'type': 'telegram_bot', 'token_enc': A.enc_key(TOKEN), 'bot_username': 'alex_bot', 'hook_hash': 'x'}
    for staff in ('alex', 'iris'):
        await A.db.staff_wiring.insert_one({'id': 'sw_' + staff, 'tenant_id': 'palverse', 'staff': staff, 'enabled': True,
                                            'channel': ch, 'brain': {'ref': MAIN, 'tools': []}})
    await A.db.staff_wiring.insert_one({'id': 'sw_noah', 'tenant_id': 'palverse', 'staff': 'noah', 'enabled': True})  # no brain
    await A.db.staff_convos.insert_one({'wid': 'sw_alex', 'chat_id': '555', 'tenant_id': 'palverse', 'staff': 'alex', 'state': {},
                                        'user': {'id': 7, 'name': 'Sam'}, 'paired_by': 'owner@pv.io'})
    await A.db.staff_convos.insert_one({'wid': 'sw_alex', 'chat_id': '777', 'tenant_id': 'palverse', 'staff': 'alex', 'state': {},
                                        'user': {'id': 9, 'name': 'Owner'}, 'paired_by': 'owner@pv.io'})
    wire = lambda: A.db.staff_wiring.find_one({'staff': 'alex'})
    async def send(text, chat='555', uid=7):
        await SW.inbound(A, await wire(), SW.Inbound(chat, text, {'id': uid, 'name': 'Sam' if uid == 7 else 'Guest'}))
    status = lambda d: SW.pool_public(A, d)['status']

    # 1. the agent host refusing a turn (409 that is not "still working") is shown with its reason, never "Agent failed."
    calls = []
    async def refuse(A_, method, path, body=None, timeout=30):
        calls.append(path)
        if path == '/claude/ra_1/message': return 409, {'error': 'Brain login: the Claude login expired. Sign in again.'}
        return await remote(A_, method, path, body, timeout)
    RAG.remote = refuse
    real = SW.ClaudeCode.run
    async def fast(self, A_, ctx): ctx['poll_s'] = 0; return await real(self, A_, ctx)
    SW.ClaudeCode.run = fast
    await A.db.staff_convos.update_one({'chat_id': '555'}, {'$set': {'state': {'session': 'ra_1', 'revision': f'r{MAIN}:agent-ws1'}}})
    await send('Hi'); await settle()
    assert 'Brain login: the Claude login expired' in sent()[-1] and 'Agent failed' not in sent()[-1], sent()[-1]
    assert not any(p.startswith('/claude/ra_1?') for p in calls), calls  # it does not wait for a reply that will never come
    b = await P.find_one({'id': MAIN}); assert b['fails'] == 1 and 'login expired' in b['last_error'] and status(b) == 'working'
    assert 'send /brain check 3 to check the connection of the brain "Main"' in sent()[-1], sent()[-1]  # 1 Backup, 2 Broken, 3 Main
    RAG.remote = remote

    # 2. three failures in a row mark the brain "Connection failed"; failures that are not about the brain do not count
    async def fail(self, A_, ctx): raise SW.WiringError(502, 'Lost the Agent session.')
    async def busy(self, A_, ctx): raise SW.WiringError(429, 'The agent host is busy.')
    SW.ClaudeCode.run = busy
    await send('one'); await settle()
    assert (await P.find_one({'id': MAIN}))['fails'] == 1
    SW.ClaudeCode.run = fail
    await send('two'); await settle()
    assert 'Connection failed' not in sent()[-1]
    await send('three'); await settle()
    b = await P.find_one({'id': MAIN})
    assert b['fails'] == 3 and status(b) == 'failed' and 'Lost the Agent session' in sent()[-1] and 'now marked Connection failed' in sent()[-1], sent()[-1]
    assert 'send /brain reconnect 3 to sign it in again, or send /brains and /brain <number> to switch' in sent()[-1], sent()[-1]
    await send('four'); await settle()
    assert 'now marked' not in sent()[-1] and 'is marked Connection failed' in sent()[-1] and '/brain reconnect 3' in sent()[-1]  # said once, then the reminder
    assert SW.pool_public(A, await P.find_one({'id': MAIN}))['last_error'] == 'Lost the Agent session.'

    # 3. a turn that works clears it
    async def ok(self, A_, ctx): return 'hello'
    SW.ClaudeCode.run = ok
    await send('five'); await settle()
    b = await P.find_one({'id': MAIN}); assert sent()[-1] == 'hello' and b['fails'] == 0 and status(b) == 'working' and 'last_error' not in b
    await SW.brain_outcome(A, {'brain': {'id': MAIN}}, SW.WiringError(403, 'sandbox rule'))  # Palverse's own rules: not the brain
    await SW.brain_outcome(A, {'brain': {'id': MAIN}}, RuntimeError('bug'))
    assert (await P.find_one({'id': MAIN}))['fails'] == 0

    # 4. /brains: the owner sees every brain, its status and who uses it; anyone else is refused
    await send('/brains', chat='777', uid=8); await settle(); assert 'Only the workspace owner' in sent()[-1]
    await send('/brains'); await settle()
    out = sent()[-1]
    assert out.startswith('🧠 Brains in this workspace:') and '1. Backup' in out and '2. Broken' in out and '3. Main ◀ this agent' in out, out
    assert '❌ Connection failed' in out and 'used by Alex, Iris' in out and 'used by no agent' in out
    await P.update_one({'id': BROKEN}, {'$set': {'last_error': 'Brain login: expired'}})
    await send('/brains'); await settle(); assert 'Last error: Brain login: expired' in sent()[-1]

    # 5. /brain <n> switches this agent only; a failed brain is refused; /brain <n> all switches every agent with a brain
    await send('/brain 2'); await settle(); assert '/brain reconnect 2 first' in sent()[-1], sent()[-1]
    await send('/brain 9'); await settle(); assert 'no brain "9"' in sent()[-1]
    await send('/brain 1', chat='777', uid=8); await settle(); assert 'Only the workspace owner' in sent()[-1]
    await send('/brain 1'); await settle()
    assert any('Switched to "Backup": Alex.' in t for t in sent()), sent()[-3:]
    assert (await wire())['brain']['ref'] == BACKUP and (await A.db.staff_wiring.find_one({'staff': 'iris'}))['brain']['ref'] == MAIN
    assert any('now uses the brain "Backup"' in t for t in sent())  # the agent's chats are told (Agent Settings notice)
    await send('/brain backup all'); await settle()
    out = next(t for t in reversed(sent()) if 'Switched' in t or 'Already' in t)
    assert 'Switched to "Backup": Iris.' in out and 'Already on "Backup": Alex.' in out, out
    assert (await A.db.staff_wiring.find_one({'staff': 'iris'}))['brain']['ref'] == BACKUP
    assert 'brain' not in await A.db.staff_wiring.find_one({'staff': 'noah'})  # an agent without a brain is left alone

    # 6. Brain Pool from the chat: add (the workspace's Cloud Brain limit applies), sign in with Claude, check, delete
    import resource_limits as RL
    from unittest.mock import AsyncMock, patch
    await send('/brain add claude'); await settle(); assert 'Use /brain add claude <name>' in sent()[-1]
    await send('/brain add claude Spare'); await settle(); assert 'Could not add "Spare"' in sent()[-1] and 'Cloud Brain' in sent()[-1], sent()[-1]
    logins = {}
    async def host(A_, method, path, body=None, timeout=30):
        if path.startswith('/claude-login/'):
            prof, att = path.split('/')[2:4]
            if method == 'POST': logins[prof] = 'waiting'
            if method == 'PUT': logins[prof] = 'connected' if body.get('code') == 'GOOD' else logins[prof]; return 202, {'status': 'starting'}
            st = logins.get(prof)
            if method == 'POST': return 202, {'status': st, 'url': 'https://claude.ai/oauth/authorize?x=1'}
            return 200, {'status': st, **({'url': 'https://claude.ai/oauth/authorize?x=1'} if st == 'waiting' else {})}
        return await remote(A_, method, path, body, timeout)
    RAG.remote, SW.LOGIN_POLL = host, 0.05
    with patch.object(RL, 'check', AsyncMock(return_value=None)):
        await send('/brain add claude Spare'); await settle()
    out = sent()[-1]
    assert out.startswith('➕ Added the brain "Spare"') and 'https://claude.ai/oauth/authorize?x=1' in out and '/brain code' in out, out
    spare = await P.find_one({'name': 'Spare'}); assert spare['tenant_id'] == 'palverse' and status(spare) == 'unverified'
    await send('/brain code', chat='777', uid=8); await settle(); assert 'Only the workspace owner' in sent()[-1]
    await send('/brain code GOOD'); await asyncio.sleep(0.5); await settle()
    assert any('Code sent' in t for t in sent()) and '✅ "Spare" is signed in and works' in sent()[-1], sent()[-3:]
    spare = await P.find_one({'name': 'Spare'}); assert status(spare) == 'working' and spare['auth'] == 'credentials_file'
    await send('/brain code GOOD'); await settle(); assert 'No sign-in is waiting' in sent()[-1]
    # numbers now: 1 Backup, 2 Broken, 3 Main, 4 Spare
    await send('/brain check 4'); await settle(); assert sent()[-1] == '✅ "Spare" works.', sent()[-1]
    async def dead(self, A_, ctx): raise SW.WiringError(502, 'Claude Code: the login expired.')
    SW.ClaudeCode.run = dead
    await send('/brain check 4'); await settle()
    assert 'did not answer: Claude Code: the login expired.' in sent()[-1] and '/brain reconnect 4' in sent()[-1], sent()[-1]
    SW.ClaudeCode.run = ok
    await send('/brain reconnect 2'); await settle(); assert 'Sign in "Broken" with Claude' in sent()[-1], sent()[-1]
    await send('/brain code BAD'); await asyncio.sleep(0.3)
    assert 'Code sent' in sent()[-1]  # still waiting: a wrong code is not taken as connected
    await send('/brain delete 1'); await settle()
    assert 'Delete the brain "Backup"?' in sent()[-1] and 'First switch Alex, Iris' in sent()[-1] and '/brain delete 1 yes' in sent()[-1]
    await send('/brain delete 1 yes'); await settle(); assert 'Could not delete "Backup"' in sent()[-1] and 'in use' in sent()[-1], sent()[-1]
    await send('/brain delete 4 yes'); await settle()
    assert sent()[-1] == '🗑 Deleted the brain "Spare".' and not await P.find_one({'name': 'Spare'})
    await P.insert_one(brain('brain_' + 'd' * 32, 'Elsewhere') | {'tenant_id': 'other', 'shared_with': ['palverse']})
    await send('/brain delete elsewhere yes'); await settle(); assert 'shared with this workspace from another one' in sent()[-1]
    # Codex: the device code is shown; the watcher sees the sign-in finish by itself, then checks the brain
    await P.insert_one(brain('brain_' + 'e' * 32, 'Zcodex') | {'type': 'codex'})
    polls = []
    async def codex_host(A_, method, path, body=None, timeout=30):
        if path.startswith('/codex-login/'):
            if method == 'POST': return 202, {'status': 'waiting', 'url': 'https://auth.openai.com/codex/device', 'code': 'ABCD-12345'}
            polls.append(path); return 200, {'status': 'connected' if len(polls) > 1 else 'waiting'}
        return await host(A_, method, path, body, timeout)
    RAG.remote = codex_host
    real_codex = SW.Codex.run; SW.Codex.run = ok
    await send('/brain reconnect zcodex'); await settle(); await asyncio.sleep(0.3)
    assert 'https://auth.openai.com/codex/device' in sent()[-2] and 'ABCD-12345' in sent()[-2], sent()[-2:]
    assert '✅ "Zcodex" is signed in and works' in sent()[-1], sent()[-2:]
    for t in list(SW._WATCH): t.cancel()

    # 7. auto-rotate: off by default; on/off in the chat and on the website; the website sets the order /brains follows
    import agent_manage as AM
    web = lambda body: SW.api(A, AM._Req(body), SW.BASE + '/_/brain-rotation', 'PUT', 'owner@pv.io', 'palverse', 'owner')
    ZC = 'brain_' + 'e' * 32
    await send('/brain rotate'); await settle(); assert 'Auto-rotate is off' in sent()[-1]
    await send('/brain rotate on', chat='777', uid=8); await settle(); assert 'Only the workspace owner' in sent()[-1]
    await send('/brain rotate on'); await settle(); assert 'Auto-rotate is on' in sent()[-1]
    assert (await A.db.brain_rotation.find_one({'_id': 'palverse'}))['enabled'] is True
    assert (await web({'order': [MAIN, MAIN]})).status_code == 400 and (await web({'order': ['brain_' + 'f' * 32]})).status_code == 400
    r = await web({'order': [MAIN, BACKUP, BROKEN, ZC]}); assert r.status_code == 200 and json.loads(r.body) == {'enabled': True, 'order': [MAIN, BACKUP, BROKEN, ZC]}
    overview = json.loads((await SW.api(A, AM._Req(None), SW.BASE, 'GET', 'owner@pv.io', 'palverse', 'owner')).body)
    assert [b['name'] for b in overview['pool']][:4] == ['Main', 'Backup', 'Broken', 'Zcodex'] and overview['rotation']['enabled'], overview['pool']
    await send('/brains'); await settle(); out = sent()[-1]
    assert '1. Main' in out and '2. Backup ◀ this agent' in out and '4. Zcodex' in out and 'Auto-rotate: on, in this order' in out, out
    # Backup fails 3 times: Alex and Iris move to the next working brain after it (Broken is skipped: it is failed)
    SW.ClaudeCode.run = fail
    for m in ('r1', 'r2', 'r3'): await send(m); await settle()
    assert any('Auto-rotate is on: its agents move to the next working brain' in t for t in sent()[-4:]), sent()[-4:]
    assert (await wire())['brain']['ref'] == ZC and (await A.db.staff_wiring.find_one({'staff': 'iris'}))['brain']['ref'] == ZC
    assert any('now uses the brain "Zcodex"' in t for t in sent()[-4:]), sent()[-4:]
    # an agent on a brain already marked failed (e.g. a failed check on the website) moves before its next turn
    await P.update_many({'id': {'$in': [ZC, 'brain_' + 'd' * 32]}}, {'$set': {'failed_by_environment': {'hosted': 10**13}}})  # Zcodex, Elsewhere (last)
    SW.ClaudeCode.run = ok
    await send('hello again'); await settle()
    assert 'hello' in sent()[-3:] and (await wire())['brain']['ref'] == MAIN, (sent()[-3:], (await wire())['brain'])  # wraps around to the top
    # no working brain left: they stay, and the chat says so
    await P.update_many({}, {'$set': {'failed_by_environment': {'hosted': 10**13}}})
    SW.ClaudeCode.run = fail
    await send('r4'); await settle()
    assert 'no other brain works right now' in sent()[-1] and (await wire())['brain']['ref'] == MAIN, sent()[-2:]
    await send('/brain rotate off'); await settle(); assert 'Auto-rotate is off' in sent()[-1]
    assert (await web({'enabled': 'yes'})).status_code == 400
    SW.Codex.run = real_codex
    RAG.remote = remote
    SW.ClaudeCode.run = real
    print('brain_failover_test ok')

asyncio.run(main())
