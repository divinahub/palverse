"""Remote Agents service: Chrome registry over a fake Grid, Claude sessions over a fake `claude` binary.
Run directly with Python; no browser, network or Claude account is used."""
import asyncio, json, os, stat, sys, tempfile, time, unittest, unittest.mock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import remote_agents as RA

class Request:
    method = 'POST'
    def __init__(self, data): self.data = data
    async def body(self): return json.dumps(self.data).encode()
class GetReq(Request):
    method = 'GET'
    def __init__(self, query=None): self.data = {}; self.query_params = query or {}
class PutReq(Request): method = 'PUT'

class FakeGrid:
    def __init__(self): self.live, self.total, self.opened, self.closed = {}, 2, [], []
    def sessions(self):
        return {'ready': True, 'free': self.total - len(self.live), 'total': self.total,
                'sessions': [{'id': k, 'start': '2026-11-28T01:00:00Z', 'version': '158'} for k in self.live]}
    def new(self, profile=None):
        sid = f'{len(self.live) + 1:032x}'; self.live[sid] = {'url': 'data:,', 'title': '', 'profile': profile}; return sid
    def page(self, sid):
        if sid not in self.live: raise RA.GridError(404, 'invalid session id')
        return {'url': self.live[sid]['url'], 'title': self.live[sid]['title']}
    def open(self, sid, url): self.page(sid); self.live[sid].update(url=url, title='Example'); self.opened.append(url)
    def screenshot(self, sid): self.page(sid); return 'iVBORw0KGgo='
    def js(self, sid, script): self.page(sid); return 'Hello page' if 'innerText' in script else 42
    def close(self, sid): self.page(sid); del self.live[sid]; self.closed.append(sid)
    def details(self):
        return {'url': 'http://127.0.0.1:4444', 'host': '127.0.0.1', 'port': 4444, 'user': 'grid', 'auth': 'basic', 'ready': True,
                'nodes': [{'version': '4.54.0', 'os': 'Windows Server 2025', 'max_sessions': self.total, 'session_timeout_s': 300,
                           'browsers': [{'name': 'chrome', 'slots': self.total, 'busy': len(self.live), 'version': '158'}]}]}

FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, sys, time
args = sys.argv[1:]
prompt = args[args.index('-p') + 1]
if prompt == '/usage':
    print(json.dumps({'local_command': 'usage', 'result': 'Current session: 0% used · resets later\nCurrent week (all models): 37% used · resets later'}))
    sys.exit(0)
if 'sleep' in prompt: time.sleep(30)
if 'agent fixture' in prompt:
    import os
    open('seen.json', 'w').write(json.dumps({'cwd': os.getcwd(), 'config': os.environ.get('CLAUDE_CONFIG_DIR'),
                                             'oauth': os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'), 'args': args}))
    if 'update yourself' in prompt: open('AGENT.md', 'w').write('Reply in Vietnamese.\n## Changes\n- 2026-11-29 owner: Vietnamese')
resumed = '--resume' in args
sid = args[args.index('--resume') + 1] if resumed else '11111111-2222-3333-4444-555555555555'
print(json.dumps({'type': 'system', 'subtype': 'init', 'session_id': sid}))
print(json.dumps({'type': 'rate_limit_event', 'rate_limit_info': {
    'rateLimitType': 'five_hour', 'utilization': 0.25, 'resetsAt': time.time() + 60}}))
print(json.dumps({'type': 'rate_limit_event', 'rate_limit_info': {
    'rateLimitType': 'seven_day', 'utilization': 0.51, 'resetsAt': time.time() + 60}}))
print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'thinking', 'thinking': 'plan it'}, {'type': 'tool_use', 'id': 'tu_1', 'name': 'Bash', 'input': {'command': 'python3 /opt/selenium-client/grid_panel.py list', 'description': 'List Chrome instances'}}]}}))
print(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'tu_1', 'content': [{'type': 'text', 'text': '0 running'}]}]}}))
print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': ('again: ' if resumed else '') + 'Done: ' + prompt}]}}))
print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': 'fail' in prompt, 'result': 'Done: ' + prompt, 'total_cost_usd': 0.25, 'num_turns': 2, 'session_id': sid}))
'''

async def wait_idle(svc, cid, timeout=10):
    for _ in range(int(timeout * 20)):
        if cid not in svc.procs: return svc.row(cid)
        await asyncio.sleep(0.05)
    raise AssertionError('session did not finish')

def data(resp): return json.loads(resp.body) if hasattr(resp, 'body') else resp

class RemoteAgentsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(); Path(self.tmp.name, 'data').mkdir()
        self.bin = Path(self.tmp.name, 'claude'); self.bin.write_text(FAKE_CLAUDE); self.bin.chmod(self.bin.stat().st_mode | stat.S_IEXEC)
        self.grid = FakeGrid()
        import mongomock; self.mdb = mongomock.MongoClient()['palverse']  # builder_ra_* collections
        self.svc = RA.RemoteAgents(self.tmp.name, grid=self.grid, claude_bin=str(self.bin), db=self.mdb)
    async def asyncTearDown(self):
        await self.svc.stop(); await asyncio.sleep(0.1); self.tmp.cleanup()

    async def test_agent_sessions_share_the_agent_workspace_and_keep_history_out_of_the_brain(self):
        profiles = Path(self.tmp.name, 'brains'); P = 'brain_' + 'c' * 32; (profiles / P).mkdir(parents=True)
        async def token(profile, auth, binary, fresh_s=0): return 'oat-' + profile[-4:]
        brain = {'profile': P, 'auth': 'credentials_file', 'tools': [], 'name': 'Max'}
        with unittest.mock.patch.object(RA, 'BRAIN_PROFILES', profiles), unittest.mock.patch.object(RA.brain_upstream, 'token', token):
            new = lambda prompt, **kw: self.svc.claude_new(Request({'tenant': 'northwind', 'prompt': prompt, 'brain': brain, 'agent': 'wren', **kw}))
            cid = data(await new('agent fixture: update yourself'))['id']; await wait_idle(self.svc, cid)
            work = Path(self.tmp.name, 'data', 'agents', 'northwind', 'wren', 'work')
            seen = json.loads((work / 'seen.json').read_text())
            self.assertEqual((os.path.realpath(seen['cwd']), seen['oauth']), (os.path.realpath(work), 'oat-cccc'))
            self.assertEqual(seen['config'], str(work.parent / 'claude')); self.assertNotIn(str(profiles), json.dumps(seen))
            # the owner's request changed AGENT.md: a version is kept, and the next turn runs with it
            v = data(await self.svc.agent_instructions('northwind', 'wren', GetReq()))
            self.assertIn('Vietnamese', v['text']); self.assertEqual([x['by'] for x in v['versions']], ['the agent'])
            # the owner changed its tools and the Shell command list: the same session resumes with them
            args = lambda: json.loads((work / 'seen.json').read_text())['args']
            self.assertNotIn('Bash', args()[args().index('--tools') + 1])
            more = {'tenant': 'northwind', 'prompt': 'agent fixture: now with shell', 'brain': {**brain, 'tools': ['shell'], 'shell_commands': ['git']}}
            self.assertEqual((await self.svc.claude_message(cid, Request(more))).status_code, 202); await wait_idle(self.svc, cid)
            a = args(); self.assertIn('--resume', a); self.assertIn('Bash', a[a.index('--tools') + 1])
            allowed = a[a.index('--allowedTools') + 1:a.index('--disallowedTools')]
            self.assertIn('Bash(git:*)', allowed); self.assertNotIn('Bash', allowed)  # limited to git, not every command
            other = {**more, 'brain': {**brain, 'profile': 'brain_' + 'd' * 32}}  # another brain instance: a new session, not this one
            self.assertEqual((await self.svc.claude_message(cid, Request(other))).status_code, 409)
            self.assertEqual((await self.svc.claude_message(cid, Request({**more, 'brain': {**brain, 'sandbox': True}}))).status_code, 409)
            (work / 'notes.txt').write_text('keep me'); (work / '.hidden').write_text('x'); os.symlink('/etc', work / 'link')
            cid2 = data(await new('agent fixture: second chat'))['id']; await wait_idle(self.svc, cid2)  # same workspace, files kept
            self.assertTrue((work / 'notes.txt').is_file()); self.assertFalse((work / '.hidden').exists() or (work / 'link').is_symlink())
            seen = json.loads((work / 'seen.json').read_text()); self.assertIn('Reply in Vietnamese.', seen['args'][seen['args'].index('--append-system-prompt') + 1])
            # the owner edits/restores it from Palverse
            put = PutReq({'tenant': 'northwind', 'text': 'Be brief.', 'by': 'owner@pv.io'})
            v = data(await self.svc.agent_instructions('northwind', 'wren', put))
            self.assertEqual(v['text'], 'Be brief.'); self.assertEqual(v['versions'][0]['by'], 'owner@pv.io')
            old = data(await self.svc.agent_instruction_version('northwind', 'wren', v['versions'][1]['id']))
            self.assertIn('Vietnamese', old['text'])
            self.assertEqual((await self.svc.agent_instructions('other', 'wren', PutReq({'tenant': 'northwind', 'text': 'x'}))).status_code, 404)
            self.assertEqual((await self.svc.claude_new(Request({'tenant': 'northwind', 'prompt': 'x', 'agent': '../x', 'brain': brain}))).status_code, 400)
            self.assertEqual((await self.svc.claude_new(Request({'tenant': 'northwind', 'prompt': 'x', 'agent': 'wren'}))).status_code, 400)  # agents need a brain

    async def test_codex_agent_sessions_run_in_the_sandbox_with_the_agent_workspace(self):
        """Codex runs the agent session like Claude: its workspace, AGENT.md, skills' tokens, MCP servers, resumed history; the
        brain's login is in the agent's folder for the turn only and goes back to the profile when Codex refreshed it."""
        profiles = Path(self.tmp.name, 'brains'); P = 'brain_' + 'e' * 32; (profiles / P).mkdir(parents=True)
        (profiles / P / 'auth.json').write_text('{"tokens": "v1"}')
        fake = Path(self.tmp.name, 'codex-fake'); seen = Path(self.tmp.name, 'codex-seen.json')
        fake.write_text(f"""#!{sys.executable}
import json, os, pathlib, sys
home = pathlib.Path(os.environ['CODEX_HOME'])
seen = {{'argv': sys.argv[1:], 'cwd': os.getcwd(), 'auth': (home / 'auth.json').read_text(), 'config': (home / 'config.toml').read_text(),
        'agents_md': (home / 'AGENTS.md').read_text()}}
pathlib.Path({str(seen)!r}).write_text(json.dumps(seen))
(home / 'auth.json').write_text('{{"tokens": "v2"}}')  # Codex refreshed the login
resume = 'resume' in sys.argv
for o in ([{{'type': 'thread.started', 'thread_id': 'th-1'}}] if not resume else []) + [{{'type': 'turn.started'}},
          {{'type': 'item.completed', 'item': {{'id': 'i1', 'type': 'command_execution', 'command': 'ls', 'aggregated_output': 'AGENT.md', 'exit_code': 0}}}},
          {{'type': 'item.completed', 'item': {{'id': 'i2', 'type': 'agent_message', 'text': 'listed' + (' again' if resume else '')}}}},
          {{'type': 'turn.completed', 'usage': {{'input_tokens': 900, 'cached_input_tokens': 800, 'output_tokens': 12}}}}]:
    print(json.dumps(o), flush=True)
""")
        fake.chmod(0o755)
        async def settled(cid):
            for _ in range(200):
                r = self.svc.row(cid)
                if r['status'] != 'running': return r
                await asyncio.sleep(0.05)
            raise AssertionError(self.svc.row(cid))
        runs = []
        def box(name, args, env, work, mounts, env_file, entrypoint=None, memory="1g"):  # the container, without docker: the fake codex with its env
            runs.append({'args': args, 'env': env, 'entrypoint': entrypoint, 'mounts': mounts})
            return ['env', *[f'{k}={v}' for k, v in env.items()], str(fake), *args[1:]]
        brain = {'profile': P, 'auth': 'login', 'tools': ['shell'], 'name': 'Condex', 'type': 'codex'}
        skill_env = {'PALVERSE_API': 'https://palverse.io', 'PALVERSE_TOKEN_MAIL': 'pvs_x'}
        mcp = {'kymo': {'url': 'https://brain.example/mcp', 'headers': {'Authorization': 'Bearer t1'}}}
        with unittest.mock.patch.object(RA, 'BRAIN_PROFILES', profiles), unittest.mock.patch.object(RA, 'SANDBOX_IMAGE', 'agent-img'), \
             unittest.mock.patch.object(RA, 'sandbox_cmd', box), unittest.mock.patch.object(RA, 'chown_tree', lambda *a: None):
            self.assertEqual((await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'x', 'brain': brain}))).status_code, 400)  # Codex runs as an agent
            cid = data(await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'list your files', 'brain': brain, 'agent': 'cat',
                                                          'skill_env': skill_env, 'mcp_servers': mcp})))['id']
            row = await settled(cid)
            self.assertEqual((row['status'], row['session_id'], row['error']), ('idle', 'th-1', None))
            got = json.loads(seen.read_text()); home = self.svc.root / cid / 'codex'
            self.assertEqual(runs[-1]['entrypoint'], 'codex'); self.assertEqual(runs[-1]['env']['CODEX_HOME'], str(home))
            self.assertEqual(os.path.realpath(got['cwd']), os.path.realpath(self.svc.work_dir(row)))  # the agent's own workspace
            self.assertEqual(got['auth'], '{"tokens": "v1"}')
            self.assertIn('[mcp_servers.kymo]', got['config']); self.assertIn('"Authorization" = "Bearer t1"', got['config'])
            self.assertNotIn('pvs_x', got['config'])  # only skills granted a scope get its token (this agent has no Email skill)
            self.assertIn('AGENT.md', got['agents_md']); self.assertIn('HOME = "/home/agent"', got['config'])
            self.assertNotIn('--disable', got['argv'])  # Shell on
            self.assertFalse((home / 'auth.json').exists() or (home / 'config.toml').exists())  # the login and tokens left with the turn
            self.assertEqual((profiles / P / 'auth.json').read_text(), '{"tokens": "v2"}')  # the refreshed login went back to the brain
            ev = data(await self.svc.claude_get(cid, after=0))['events']
            self.assertEqual([e['kind'] for e in ev], ['prompt', 'tool', 'tool_result', 'text', 'result'])
            self.assertEqual(self.svc.events(cid, 4)[0][0]['text'], 'listed')
            self.assertEqual(ev[-1]['usage'], {'input_tokens': 900, 'output_tokens': 12})
            # the next message resumes the same Codex conversation; a Shell limited to some programs is off for Codex
            more = {'tenant': 'palverse', 'prompt': 'again', 'brain': {**brain, 'shell_commands': ['git']}}
            self.assertEqual((await self.svc.claude_message(cid, Request(more))).status_code, 202); await settled(cid)
            got = json.loads(seen.read_text())
            self.assertEqual(got['argv'][:2], ['exec', 'resume']); self.assertIn('th-1', got['argv']); self.assertIn('shell_tool', got['argv'])
            self.assertEqual(got['auth'], '{"tokens": "v2"}')
            with unittest.mock.patch.object(RA, 'sandbox_cmd', side_effect=OSError('unavailable')):
                self.assertEqual((await self.svc.claude_message(cid, Request(more))).status_code, 503)
            self.assertFalse((home / 'auth.json').exists() or (home / 'config.toml').exists())
            self.assertNotIn(cid, self.svc.boxes)
            # Claude cannot take over a Codex session: another brain is a new session
            self.assertEqual((await self.svc.claude_message(cid, Request({**more, 'brain': {**brain, 'type': 'claude_code', 'auth': 'credentials_file'}}))).status_code, 409)

    async def test_images_sent_with_a_message_land_in_the_session_inbox(self):
        import base64
        img = {'name': 'img-1.png', 'data': base64.b64encode(b'\x89PNG fixture').decode()}
        cid = data(await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'hello', 'files': [img]})))['id']
        await wait_idle(self.svc, cid)
        self.assertEqual(Path(self.tmp.name, 'data', 'remote-agents', cid, 'work', 'inbox', 'img-1.png').read_bytes(), b'\x89PNG fixture')
        r = await self.svc.claude_message(cid, Request({'tenant': 'palverse', 'prompt': 'a file', 'files': [{'name': 'tg-1-1-report.pdf', 'data': img['data']}]}))
        self.assertEqual(r.status_code, 202); await wait_idle(self.svc, cid)  # files of any type, under a safe name Palverse gives
        self.assertTrue(Path(self.tmp.name, 'data', 'remote-agents', cid, 'work', 'inbox', 'tg-1-1-report.pdf').is_file())
        for bad in ([{'name': '../x.png', 'data': img['data']}], [img] * 5, [{'name': 'A.exe', 'data': img['data']}], [{'name': 'a.p/df', 'data': img['data']}], 'x'):
            self.assertEqual((await self.svc.claude_message(cid, Request({'tenant': 'palverse', 'prompt': 'again', 'files': bad}))).status_code, 400)
        r = await self.svc.claude_message(cid, Request({'tenant': 'palverse', 'prompt': 'again', 'files': [dict(img, name='img-2.webp')]}))
        self.assertEqual(r.status_code, 202); await wait_idle(self.svc, cid)
        self.assertTrue(Path(self.tmp.name, 'data', 'remote-agents', cid, 'work', 'inbox', 'img-2.webp').is_file())

    async def test_status_reports_running_chrome_and_claude_usage(self):
        self.grid.new()
        r = data(await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'hello'})))
        await wait_idle(self.svc, r['id'])
        self.svc.record_usage('expired', {'rateLimitType': 'five_hour', 'utilization': 0.9, 'resetsAt': 1})
        self.svc.record_usage('another', {'rateLimitType': 'five_hour', 'utilization': 0})
        status = await self.svc.status()
        self.assertEqual(status['grid']['running'], 1)
        self.assertEqual(status['claude']['usage'], {
            'server': {'five_hour': 25, 'seven_day': 51}, 'another': {'five_hour': 0}})

    async def test_codex_device_login_saves_only_completed_credentials(self):
        folder = Path(self.tmp.name)
        binary = folder / 'codex'
        complete = folder / 'finish-login'
        binary.write_text(f'#!{sys.executable}\nimport os, pathlib, time\n'
                          'print("Code: ABCD-12345", flush=True)\n'
                          f'while not pathlib.Path({str(complete)!r}).exists(): time.sleep(0.01)\n'
                          'pathlib.Path(os.environ["CODEX_HOME"], "auth.json").write_text("{}")\n')
        binary.chmod(0o700)
        profile, attempt = 'brain_' + 'a' * 32, 'b' * 32
        profiles = folder / 'profiles'
        with unittest.mock.patch.dict(os.environ, {'RA_CODEX_BIN': str(binary)}), unittest.mock.patch.object(RA, 'BRAIN_PROFILES', profiles):
            self.assertEqual((await self.svc.codex_login_start(profile, attempt)).status_code, 202)
            for _ in range(100):
                state = await self.svc.browser_login_status(profile, attempt)
                if state['status'] == 'waiting': break
                await asyncio.sleep(0.01)
            self.assertEqual(state.get('code'), 'ABCD-12345')
            self.assertFalse((profiles / profile / 'auth.json').exists())
            complete.touch()
            await asyncio.wait_for(self.svc.browser_logins[profile]['task'], 5)
            self.assertEqual(await self.svc.browser_login_status(profile, attempt), {'status': 'connected'})
            self.assertEqual((profiles / profile / 'auth.json').stat().st_mode & 0o777, 0o600)

    async def test_claude_browser_login_accepts_code_and_saves_credentials(self):
        folder = Path(self.tmp.name)
        self.bin.write_text(f'#!{sys.executable}\nimport os, pathlib, sys\n'
                            'print("Opening browser to sign in...", flush=True)\n'
                            'print("If the browser did not open, visit: https://claude.com/cai/oauth/authorize?code=true&test=1", flush=True)\n'
                            'if sys.stdin.readline().strip() != "fixture-code": sys.exit(1)\n'
                            'pathlib.Path(os.environ["CLAUDE_CONFIG_DIR"], ".credentials.json").write_text("{}")\n')
        profile, attempt = 'brain_' + 'a' * 32, 'b' * 32
        profiles = folder / 'profiles'
        with unittest.mock.patch.object(RA, 'BRAIN_PROFILES', profiles):
            self.assertEqual((await self.svc.claude_login_start(profile, attempt)).status_code, 202)
            for _ in range(100):
                state = await self.svc.browser_login_status(profile, attempt)
                if state['status'] == 'waiting': break
                await asyncio.sleep(0.01)
            self.assertEqual(state.get('url'), 'https://claude.com/cai/oauth/authorize?code=true&test=1')  # Claude Code 2.1.3xx
            self.assertFalse((profiles / profile / '.credentials.json').exists())
            response = await self.svc.claude_login_complete(profile, attempt, Request({'tenant': 'palverse', 'code': 'fixture-code'}))
            self.assertEqual(response.status_code, 202)
            await asyncio.wait_for(self.svc.browser_logins[profile]['task'], 5)
            self.assertEqual(await self.svc.browser_login_status(profile, attempt), {'status': 'connected'})
            self.assertEqual((profiles / profile / '.credentials.json').stat().st_mode & 0o777, 0o600)

    async def test_usage_command_is_cached_per_profile(self):
        with unittest.mock.patch.object(self.svc, 'read_claude_usage', wraps=self.svc.read_claude_usage) as read:
            expected = {'usage': {'five_hour': 0, 'seven_day': 37}}
            request = Request({'tenant': 'palverse'})
            self.assertEqual(await self.svc.claude_usage(request), expected)
            self.assertEqual(await self.svc.claude_usage(request), expected)
            profile = 'brain_' + 'a' * 32
            with unittest.mock.patch.object(RA, 'BRAIN_PROFILES', Path(self.tmp.name)):
                Path(self.tmp.name, profile).mkdir()
                self.assertEqual(await self.svc.claude_usage(Request({'tenant': 'palverse', 'brain': {
                    'profile': profile, 'auth': 'login'}})), expected)
            self.assertEqual(read.call_count, 2)

    async def test_chrome_hold_keeps_instance_alive(self):
        pings = []; page = self.grid.page
        self.grid.page = lambda sid: (pings.append(sid), page(sid))[1]
        sid = data(await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'alex'}), owner='acme'))['id']
        for bad in (-1, 31, 'x', True):
            self.assertEqual((await self.svc.chrome_hold(sid, Request({'tenant': 'acme', 'minutes': bad}), owner='acme')).status_code, 400)
        self.assertEqual((await self.svc.chrome_hold(sid, Request({'tenant': 'acme', 'minutes': 5}), owner='other')).status_code, 404)  # not theirs
        with unittest.mock.patch.object(RA, 'HOLD_PING_S', 0.05):
            r = data(await self.svc.chrome_hold(sid, Request({'tenant': 'acme', 'minutes': 10}), owner='acme'))
            self.assertEqual(r.get('minutes'), 10, r); self.assertGreater(r['held_until'], time.time() + 590)
            n = len(pings); await asyncio.sleep(0.2)
            self.assertGreater(len(pings), n)  # the Grid is asked for the page while nobody drives it
            self.assertIsNone(data(await self.svc.chrome_hold(sid, Request({'tenant': 'acme', 'minutes': 0}), owner='acme'))['held_until'])
            await asyncio.sleep(0); self.assertNotIn(sid, self.svc.holds)
            await self.svc.chrome_hold(sid, Request({'tenant': 'acme', 'minutes': 10}), owner='acme')
            self.assertEqual(data(await self.svc.chrome_close(sid, owner='acme')), {'ok': True})
            await asyncio.sleep(0); self.assertNotIn(sid, self.svc.holds)  # closing ends the hold
            self.assertEqual((await self.svc.chrome_hold(sid, Request({'tenant': 'acme', 'minutes': 5}), owner='acme')).status_code, 404)

    async def test_chrome_registry_and_actions(self):
        external = self.grid.new()  # started outside Palverse (e.g. from a Mac)
        r = data(await self.svc.chrome_new(Request({'tenant': 'palverse', 'label': 'research'})))
        sid = r['id']
        lst = data(await self.svc.chrome_list())
        by = {x['id']: x for x in lst['instances']}
        self.assertEqual(by[sid]['tenant'], 'palverse'); self.assertEqual(by[sid]['via'], 'palverse'); self.assertEqual(by[sid]['label'], 'research')
        self.assertEqual(by[external]['via'], 'external'); self.assertIsNone(by[external]['tenant'])
        self.assertEqual(lst['free'], 0)
        full = await self.svc.chrome_new(Request({'tenant': 'palverse'}))
        self.assertEqual(full.status_code, 409)
        self.assertEqual((await self.svc.chrome_open(sid, Request({'tenant': 'palverse', 'url': 'javascript:alert(1)'}))).status_code, 400)
        opened = data(await self.svc.chrome_open(sid, Request({'tenant': 'palverse', 'url': 'https://example.com'})))
        self.assertEqual((opened['title'], opened['url']), ('Example', 'https://example.com')); self.assertTrue(opened['screenshot'])
        self.assertEqual(data(await self.svc.chrome_text(sid))['text'], 'Hello page')
        self.assertEqual(data(await self.svc.chrome_js(sid, Request({'tenant': 'palverse', 'script': 'return 6*7'})))['result'], 42)
        self.assertEqual((await self.svc.chrome_text('not-an-id')).status_code, 400)
        self.assertEqual(data(await self.svc.chrome_close(sid)), {'ok': True})
        self.assertEqual(data(await self.svc.chrome_close(sid)), {'ok': True})  # already gone is fine
        self.assertIsNone(self.svc.chrome.find_one({'_id': sid}))
        # a quick list (details=0) must not touch the instances: it reuses the last known page
        sid3 = data(await self.svc.chrome_new(Request({'tenant': 'palverse'})))['id']
        await self.svc.chrome_open(sid3, Request({'tenant': 'palverse', 'url': 'https://example.com'}))
        touched = []
        real_page = self.grid.page
        self.grid.page = lambda s: (touched.append(s), real_page(s))[1]
        quick = {x['id']: x for x in data(await self.svc.chrome_list(details=0))['instances']}
        self.assertEqual(touched, []); self.assertEqual(quick[sid3]['title'], 'Example'); self.assertEqual(quick[external]['url'], 'data:,')  # from the earlier full list
        await self.svc.chrome_list(details=1); self.assertIn(sid3, touched)
        self.grid.page = real_page
        await self.svc.chrome_close(sid3)
        # an instance that timed out on the Grid drops out of the registry on the next list
        sid2 = data(await self.svc.chrome_new(Request({'tenant': 'palverse'})))['id']; del self.grid.live[sid2]
        await self.svc.chrome_list()
        self.assertIsNone(self.svc.chrome.find_one({'_id': sid2}))

    async def test_bad_tenant_and_profile(self):
        self.assertEqual((await self.svc.chrome_new(Request({'tenant': '../x'}))).status_code, 400)
        self.assertEqual((await self.svc.chrome_new(Request({'tenant': 'palverse', 'profile': 'a b'}))).status_code, 400)

    async def test_owner_scoped_chrome_one_per_workspace(self):
        """?owner= (an agent's Chrome skill through Palverse): a workspace sees and drives only its own instance, holds one at a time,
        and the same agent asking again gets its open one back."""
        mine = data(await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'alex', 'profile': 'pv_a'}), owner='acme'))
        self.assertNotIn('reused', mine)
        self.assertEqual(self.grid.live[mine['id']]['profile'], 'pv_a')
        again = data(await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'alex', 'profile': 'pv_a'}), owner='acme'))
        self.assertEqual(again, {'id': mine['id'], 'reused': True})
        other_agent = await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'bea', 'profile': 'pv_b'}), owner='acme')
        self.assertEqual(other_agent.status_code, 409)
        self.assertEqual((await self.svc.chrome_new(Request({'tenant': 'other'}), owner='acme')).status_code, 400)  # owner must match
        theirs = data(await self.svc.chrome_new(Request({'tenant': 'friend', 'agent': 'kim'}), owner='friend'))['id']
        # another workspace's instance does not exist for acme
        for call in (self.svc.chrome_text(theirs, owner='acme'), self.svc.chrome_screenshot(theirs, owner='acme'), self.svc.chrome_close(theirs, owner='acme'),
                     self.svc.chrome_open(theirs, Request({'tenant': 'acme', 'url': 'https://example.com'}), owner='acme'),
                     self.svc.chrome_js(theirs, Request({'tenant': 'acme', 'script': 'return 1'}), owner='acme')):
            self.assertEqual((await call).status_code, 404)
        self.assertIn(theirs, self.grid.live)
        lst = data(await self.svc.chrome_list(details=0, owner='acme'))
        self.assertEqual([x['id'] for x in lst['instances']], [mine['id']]); self.assertEqual(lst['instances'][0]['agent'], 'alex'); self.assertEqual(lst['limit'], 1)
        self.assertEqual(len(data(await self.svc.chrome_list(details=0))['instances']), 2)  # the console still sees everything
        self.assertEqual(data(await self.svc.chrome_text(mine['id'], owner='acme'))['text'], 'Hello page')
        self.assertEqual(data(await self.svc.chrome_close(mine['id'], owner='acme')), {'ok': True})
        # closed: the workspace's other agent may start its own now
        self.assertTrue(data(await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'bea'}), owner='acme'))['id'])
        # an instance the Grid closed (idle timeout) no longer counts against the workspace
        self.grid.live.clear()
        self.assertTrue(data(await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'alex'}), owner='acme'))['id'])

    async def test_claude_session_turns(self):
        r = await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'open vnexpress', 'model': 'sonnet'}))
        self.assertEqual(r.status_code, 202); cid = data(r)['id']
        row = await wait_idle(self.svc, cid)
        self.assertEqual(row['status'], 'idle'); self.assertEqual(row['session_id'], '11111111-2222-3333-4444-555555555555')
        self.assertAlmostEqual(row['cost'], 0.25); self.assertEqual(row['turns'], 1); self.assertEqual(row['model'], 'sonnet')
        got = data(await self.svc.claude_get(cid))
        kinds = [e['kind'] for e in got['events']]
        self.assertEqual(kinds, ['prompt', 'thinking', 'tool', 'tool_result', 'text', 'result'])
        self.assertIn('grid_panel.py list', got['events'][2]['text'])
        tool, res = got['events'][2], got['events'][3]
        self.assertEqual((tool['id'], tool['desc'], res['id'], res['text']), ('tu_1', 'List Chrome instances', 'tu_1', '0 running'))
        self.assertIn('grid_panel.py list', tool['input'])
        # second message resumes the same Claude session; `after` returns only new events
        self.assertEqual((await self.svc.claude_message(cid, Request({'tenant': 'palverse', 'prompt': 'now summarise'}))).status_code, 202)
        row = await wait_idle(self.svc, cid)
        self.assertEqual(row['turns'], 2); self.assertAlmostEqual(row['cost'], 0.5)
        more = data(await self.svc.claude_get(cid, after=got['next']))
        first = more['events'][0]
        self.assertEqual((first['kind'], first['turn'], first['text']), ('prompt', 2, 'now summarise')); self.assertIsInstance(first['ts'], float)
        self.assertTrue(any(e['kind'] == 'text' and e['text'].startswith('again:') for e in more['events']))
        lst = data(await self.svc.claude_list(GetReq(query={})))
        self.assertEqual([s['id'] for s in data(await self.svc.claude_list(GetReq(query={'since': str(int(time.time()) + 60)})))['sessions']], [])  # nothing active after now
        self.assertEqual((await self.svc.claude_list(GetReq(query={'since': 'x'}))).status_code, 400)
        self.assertEqual([s['id'] for s in lst['sessions']], [cid]); self.assertIsInstance(lst['host'], list)
        self.assertEqual(data(await self.svc.claude_delete(cid)), {'ok': True})
        self.assertFalse(Path(self.tmp.name, 'data', 'remote-agents', cid).exists())

    async def test_claude_failure_stop_and_limits(self):
        cid = data(await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'please fail'})))['id']
        row = await wait_idle(self.svc, cid)
        self.assertEqual(row['status'], 'failed')
        self.assertEqual((await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'x', 'model': 'gpt'}))).status_code, 400)
        self.assertEqual((await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': '  '}))).status_code, 400)
        slow = [data(await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'sleep please', **({'label': 'Max · Automation “Morning brief”'} if i == 0 else {})})))['id']
                for i in range(RA.MAX_RUNNING)]
        full = await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'one more'}))
        self.assertEqual(full.status_code, 429)  # it says what is running: this workspace's by label (or agent + prompt), others counted
        err = json.loads(full.body)['error']
        self.assertIn('Max · Automation “Morning brief”', err); self.assertIn('“sleep please”', err); self.assertTrue(err.endswith('Wait or stop one.'), err)
        other = json.loads((await self.svc.claude_new(Request({'tenant': 'acme', 'prompt': 'x'}))).body)['error']
        self.assertIn(f'{RA.MAX_RUNNING} sessions of another workspace', other); self.assertNotIn('Morning brief', other); self.assertNotIn('sleep', other)
        self.assertEqual((await self.svc.claude_message(slow[0], Request({'tenant': 'palverse', 'prompt': 'hi'}))).status_code, 409)
        self.assertEqual((await self.svc.claude_delete(slow[0])).status_code, 409)
        for c in slow: self.assertTrue(data(await self.svc.claude_stop(c))['running'])
        for c in slow: self.assertEqual((await wait_idle(self.svc, c))['status'], 'stopped')
        self.assertEqual((await self.svc.claude_get('ra_000000000000')).status_code, 404)

    async def test_one_website_builder_at_a_time(self):
        site, other = json.dumps({'type': 'claude_code', 'tools': ['website']}), json.dumps({'type': 'claude_code', 'tools': ['shell']})
        self.svc.claude.insert_many([{'_id': 'ra_00000000000a', 'id': 'ra_00000000000a', 'brain': other}, {'_id': 'ra_00000000000b', 'id': 'ra_00000000000b', 'brain': site}])
        self.svc.procs['ra_00000000000a'] = object()  # another agent working: Website Builder work may still start
        self.svc.capacity(website=True)
        self.svc.procs['ra_00000000000b'] = object()  # a Website Builder turn working: a second one waits
        with self.assertRaises(RA.GridError) as e: self.svc.capacity(website=True)
        self.assertEqual(e.exception.code, 429)
        self.svc.procs.pop('ra_00000000000a')
        self.svc.capacity(website=False)  # other agents are not held back by it
        self.svc.procs.clear(); self.svc.jobs.insert_one({'_id': 'j1', 'status': 'running'})  # a builder job counts too
        with self.assertRaises(RA.GridError): self.svc.capacity(website=True)
        self.svc.jobs.delete_many({}); self.svc.capacity(website=True)

    async def test_allowed_tools_are_passed(self):
        argv_file = Path(self.tmp.name, 'argv.json')
        spy = Path(self.tmp.name, 'claude-spy'); spy.write_text(FAKE_CLAUDE.replace("args = sys.argv[1:]", f"args = sys.argv[1:]; open({str(argv_file)!r}, 'w').write(json.dumps(args))"))
        spy.chmod(spy.stat().st_mode | stat.S_IEXEC); self.svc.claude_bin = str(spy)
        with unittest.mock.patch.dict(os.environ, {'RA_ALLOWED_TOOLS': 'Bash(python3 /x/grid_panel.py:*)\n\nBash(sleep:*)\n'}):
            cid = data(await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'hello'})))['id']
            await wait_idle(self.svc, cid)
        argv = json.loads(argv_file.read_text())
        self.assertEqual(argv[argv.index('--allowedTools') + 1:], ['Bash(python3 /x/grid_panel.py:*)', 'Bash(sleep:*)'])

    async def test_model_switch_keeps_the_conversation(self):
        argv_file = Path(self.tmp.name, 'argv.json')
        spy = Path(self.tmp.name, 'claude-spy'); spy.write_text(FAKE_CLAUDE.replace("args = sys.argv[1:]", f"args = sys.argv[1:]; open({str(argv_file)!r}, 'w').write(json.dumps(args))"))
        spy.chmod(spy.stat().st_mode | stat.S_IEXEC); self.svc.claude_bin = str(spy)
        cid = data(await self.svc.claude_new(Request({'tenant': 'palverse', 'prompt': 'hello', 'model': 'sonnet'})))['id']; await wait_idle(self.svc, cid)
        async def say(**kw):
            r = await self.svc.claude_message(cid, Request({'tenant': 'palverse', 'prompt': 'more', **kw})); await wait_idle(self.svc, cid)
            argv = json.loads(argv_file.read_text()); self.assertIn('--resume', argv)
            return r.status_code, argv[argv.index('--model') + 1] if '--model' in argv else ''
        self.assertEqual(await say(model='opus'), (202, 'opus'))
        self.assertEqual(await say(), (202, 'opus'))  # not sent: stays as it is
        self.assertEqual((await say(model='gpt'))[0], 400)
        self.assertEqual(await say(model=''), (202, ''))  # back to the account's default

    async def test_staff_brain_turn_credentials_and_output(self):
        runner = Path(self.tmp.name, 'brain-cli')
        runner.write_text("""#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
codex = sys.argv[1] == 'exec'
key = os.getenv('CODEX_API_KEY' if codex else 'ANTHROPIC_API_KEY')
assert key == ('unit-test-key' if prompt == 'token' else None)
assert 'unit-test-key' not in sys.argv
assert 'BUILDER_SECRET' not in os.environ
if codex:
    print(json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Codex reply'}}))
    print(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 1200, 'cached_input_tokens': 1000, 'output_tokens': 34}}))
else:
    print(json.dumps({'result': 'Claude reply'}))
""")
        runner.chmod(0o700)
        self.svc.claude_bin = str(runner)
        with unittest.mock.patch.dict(os.environ, {'RA_CODEX_BIN': str(runner), 'BUILDER_SECRET': 'test-only'}):
            for kind, expected in [('claude_code', 'Claude reply'), ('codex', 'Codex reply')]:
                for auth in ('login', 'token'):
                    turn = 'a' * 32
                    token = 'unit-test-key' if auth == 'token' else ''
                    response = await self.svc.brain_start(turn, Request(
                        {'tenant': 'palverse', 'type': kind, 'auth': auth, 'token': token, 'prompt': auth}))
                    self.assertEqual(response.status_code, 202)
                    await asyncio.wait_for(self.svc.brain_turns[turn][1], 5)
                    usage = {'usage': {'input_tokens': 1200, 'output_tokens': 34}} if kind == 'codex' else {}  # Codex reports its tokens
                    self.assertEqual(await self.svc.brain_result(turn), {'status': 'done', 'reply': expected, **usage})
                    await self.svc.brain_cancel(turn)
                    self.assertEqual((await self.svc.brain_result(turn)).status_code, 404)

    async def test_staff_brain_uses_the_selected_claude_profile(self):
        profile = 'brain_' + 'a' * 32
        directory = Path(self.tmp.name, '.palverse-brains', profile)
        directory.mkdir(parents=True)
        credentials = directory / '.credentials.json'
        credentials.write_text(json.dumps({'claudeAiOauth': {'accessToken': 'fixture'}}))
        credentials.chmod(0o600)
        token = directory / 'setup-token'
        token.write_text('setup-token-fixture')
        token.chmod(0o600)
        runner = Path(self.tmp.name, 'brain-cli')
        runner.write_text("""#!/usr/bin/env python3
import json, os, pathlib, sys
config = pathlib.Path(os.environ['CLAUDE_CONFIG_DIR'])
assert not os.getenv('ANTHROPIC_API_KEY')
if sys.stdin.read() == 'credentials_file':
    assert json.loads((config / '.credentials.json').read_text())['claudeAiOauth']['accessToken'] == 'fixture'
    assert 'CLAUDE_CODE_OAUTH_TOKEN' not in os.environ
else:
    assert os.getenv('CLAUDE_CODE_OAUTH_TOKEN') == 'setup-token-fixture'
print(json.dumps({'result': 'Authenticated'}))
""")
        runner.chmod(0o700)
        with unittest.mock.patch.object(RA, 'BRAIN_PROFILES', Path(self.tmp.name, '.palverse-brains')):
            for auth in ('credentials_file', 'setup_token'):
                result = await self.svc.brain_execute(str(runner), 'claude_code', auth, '', '', auth, profile)
                self.assertEqual(result, {'status': 'done', 'reply': 'Authenticated'})
            credentials.chmod(0o644)
            result = await self.svc.brain_execute(str(runner), 'claude_code', 'credentials_file', '', '', 'check', profile)
            self.assertEqual(result['status'], 'failed')

    async def test_pasted_claude_credentials_replace_only_after_a_reply(self):
        profile = 'brain_' + 'b' * 32
        runner = Path(self.tmp.name, 'auth-cli')
        runner.write_text("""#!/usr/bin/env python3
import json, os, pathlib, sys
data = json.loads((pathlib.Path(os.environ['CLAUDE_CONFIG_DIR']) / '.credentials.json').read_text())
if data['claudeAiOauth']['accessToken'] == 'rejected':
    sys.exit(1)
print(json.dumps({'result': 'OK'}))
""")
        runner.chmod(0o700)
        with unittest.mock.patch.object(RA, 'BRAIN_PROFILES', Path(self.tmp.name, '.palverse-brains')):
            destination = Path(self.tmp.name, '.palverse-brains', profile, '.credentials.json')
            for value in ('accepted', 'rejected'):
                credential = self.svc.brain_credential(
                    'credentials_file', json.dumps({'claudeAiOauth': {'accessToken': value}}))
                result = await self.svc.brain_execute(
                    str(runner), 'claude_code', 'credentials_file', '', '', 'check', profile, credential)
                self.assertEqual(result['status'], 'done' if value == 'accepted' else 'failed')
                self.assertEqual(json.loads(destination.read_text())['claudeAiOauth']['accessToken'], 'accepted')
                self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(RA.GridError):
                self.svc.brain_credential('credentials_file', '{"accessToken":"wrong shape"}')

    def test_public_chrome_blocks_private_resources(self):
        for url in ('http://example.com/', 'https://example.com:8080/', 'https://user@example.com/'):
            with self.assertRaises(ValueError):
                RA.public_browser_resource(url)
        private = [(2, 1, 6, '', ('127.0.0.1', 443))]
        with unittest.mock.patch.object(RA.socket, 'getaddrinfo', return_value=private), \
             unittest.mock.patch.object(RA.socket, 'socket') as connect:
            with self.assertRaises(ValueError):
                RA.public_browser_resource('https://private.example/')
            connect.assert_not_called()

    async def test_claude_returns_remote_chrome_screenshot(self):
        runner = Path(self.tmp.name, 'browser-cli')
        runner.write_text("""#!/usr/bin/env python3
import json, sys
assert 'Promotion fixture' in sys.stdin.read()
print(json.dumps({'result': 'The page has a promotion.'}))
""")
        runner.chmod(0o700)
        self.grid.public_capture = unittest.mock.AsyncMock(return_value=('Promotion fixture', 'png-data'))
        outcome = await self.svc.brain_execute(
            str(runner), 'claude_code', 'token', 'test-key', '', 'Check the page', None,
            browse_url='https://example.com/')
        self.grid.public_capture.assert_awaited_once_with('https://example.com/')
        self.assertEqual(outcome, {'status': 'done', 'reply': 'The page has a promotion.', 'screenshot': 'png-data'})

    def test_cli_failure_reports_reason_without_raw_diagnostics(self):
        failures = [(b'401 invalid_grant token=secret-test-value', 'rejected the Claude login JSON'),
                    (b'429 rate limit secret-test-value', 'usage, rate, or billing limit'),
                    (b'unknown option --test secret-test-value', 'does not support'),
                    (b'ECONNRESET secret-test-value', 'could not complete a connection')]
        for stderr, expected in failures:
            result = self.svc.brain_failure('Claude Code', 'credentials_file', b'', stderr)
            self.assertIn(expected, result['error'])
            self.assertNotIn('secret-test-value', result['error'])

    async def test_status_details(self):
        quick = await self.svc.status()
        self.assertNotIn('host', quick); self.assertNotIn('nodes', quick['grid'])
        full = await self.svc.status(details=1)
        self.assertEqual((full['grid']['host'], full['grid']['port'], full['grid']['nodes'][0]['max_sessions']), ('127.0.0.1', 4444, 2))
        self.assertNotIn('password', json.dumps(full).lower())
        c = full['claude']
        self.assertEqual(c['path'], str(self.bin)); self.assertEqual(c['turn_timeout_s'], RA.TURN_TIMEOUT); self.assertIn('sonnet', c['models'])
        self.assertTrue(full['host']['hostname']); self.assertEqual(full['host']['pid'], os.getpid())

    def test_grid_details_never_return_password(self):
        env = Path(self.tmp.name, 'sel.env'); env.write_text('SELENIUM_URL=http://10.0.0.5:4444\nSELENIUM_USER=grid\nSELENIUM_PASSWORD=s3cret-value\n')
        g = RA.Grid(str(env))
        g.call = lambda *a, **k: {'ready': True, 'message': 'Selenium Grid ready.', 'nodes': [{'uri': 'http://127.0.0.1:4444', 'availability': 'UP', 'version': '4.54.0 (revision f37502c)',
            'osInfo': {'name': 'Windows Server 2025', 'version': '10.0', 'arch': 'amd64'}, 'maxSessions': 4, 'sessionTimeout': 300000, 'heartbeatPeriod': 60000,
            'slots': [{'stereotype': {'browserName': 'chrome'}, 'session': {'capabilities': {'browserVersion': '158.0'}}}, {'stereotype': {'browserName': 'chrome'}, 'session': None}]}]}
        d = g.details()
        self.assertEqual((d['host'], d['port'], d['user'], d['auth']), ('10.0.0.5', 4444, 'grid', 'basic'))
        n = d['nodes'][0]
        self.assertEqual((n['os'], n['max_sessions'], n['session_timeout_s']), ('Windows Server 2025 10.0 amd64', 4, 300))
        self.assertEqual(n['browsers'], [{'name': 'chrome', 'slots': 2, 'busy': 1, 'version': '158.0'}])
        self.assertNotIn('s3cret-value', json.dumps(d))

    def test_brain_instance_tool_policy(self):
        profiles = Path(self.tmp.name, 'brains'); prof = profiles / ('brain_' + 'a' * 32); prof.mkdir(parents=True)
        (prof / '.credentials.json').write_text('{}'); d = Path(self.tmp.name, 'sess'); d.mkdir()
        sk = Path(self.tmp.name, 'skills')
        for sid, conf in (('remote-chrome', {'tools': ['Bash', 'Read'], 'requires': ['/opt/selenium-client/grid_panel.py'], 'deny': ['Read(//opt/selenium-client/.env)'],
                                             'allow': ['Bash(python3 /opt/selenium-client/grid_panel.py:*)', 'Bash(sleep:*)'], 'hooks': ['screenshot']}),
                          ('email', {'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/mail.py:*)'], 'grants': ['mail'], 'agent_only': True}),
                          ('second-brain', {'tools': ['Read'], 'agent_only': True})):
            (sk / sid).mkdir(parents=True); (sk / sid / 'palverse.json').write_text(json.dumps(conf))
            (sk / sid / 'SKILL.md').write_text(f'---\nname: {sid}\ndescription: The {sid} skill.\n---\n# {sid}\nuse grid_panel.py')
        with unittest.mock.patch.object(RA, 'BRAIN_PROFILES', profiles), unittest.mock.patch.object(RA.skills, 'SKILLS_DIR', str(sk)):
            spec = lambda tools, auth='credentials_file', profile='brain_' + 'a' * 32: RA.brain_spec({'profile': profile, 'auth': auth, 'tools': tools})
            args, env = self.svc.brain_args_env(spec([]), None, d)
            self.assertEqual(args[args.index('--tools') + 1], ''); self.assertNotIn('--allowedTools', args)
            self.assertEqual(env['CLAUDE_CONFIG_DIR'], str(prof)); self.assertNotIn('ANTHROPIC_API_KEY', env)
            args, _ = self.svc.brain_args_env(spec(['remote-chrome']), None, d)
            self.assertEqual(args[args.index('--tools') + 1], 'Bash,Read')
            allowed = args[args.index('--allowedTools') + 1:args.index('--disallowedTools')]
            self.assertIn('Bash(python3 /opt/selenium-client/grid_panel.py:*)', allowed); self.assertNotIn('Bash', allowed)
            prompt = args[args.index('--append-system-prompt') + 1]  # an index of the skills; the agent reads SKILL.md on demand
            self.assertIn('- remote-chrome: The remote-chrome skill.', prompt); self.assertIn('remote-chrome/SKILL.md', prompt)
            self.assertNotIn('use grid_panel.py', prompt); self.assertIn('Read(//opt/selenium-client/.env)', args[args.index('--disallowedTools') + 1:])
            agent = Path(self.tmp.name, 'agents', 'northwind', 'wren'); (agent / 'work').mkdir(parents=True)
            args, env = self.svc.brain_args_env(spec(['website']), None, d, agent, 'oat-token')  # an agent: files in its workspace only
            self.assertEqual(args[args.index('--tools') + 1], 'Edit,Glob,Grep,Read,Write'); self.assertNotIn('Bash', args)
            self.assertEqual(args[args.index('--allowedTools') + 1:args.index('--disallowedTools')],
                             ['Read(./**)', 'Glob(./**)', 'Grep(./**)', 'Edit(./**)', 'Write(./**)'])
            prompt = args[args.index('--append-system-prompt') + 1]
            self.assertIn('AGENT.md does not exist yet', prompt)
            self.assertEqual((env['CLAUDE_CODE_OAUTH_TOKEN'], env['CLAUDE_CONFIG_DIR']), ('oat-token', str(agent / 'claude')))
            # second-brain: work/brain/ in its workspace, and its workspace's company folder (rules, --add-dir, brief); nothing without the skill
            company = self.svc.company_brains_root / 'northwind'
            args, _ = self.svc.brain_args_env(spec(['second-brain']), None, d, agent, 'oat-token')
            self.assertTrue((agent / 'work' / 'brain').is_dir()); self.assertTrue(company.is_dir())
            allowed = args[args.index('--allowedTools') + 1:args.index('--disallowedTools')]
            for t in ('Read', 'Glob', 'Grep', 'Edit', 'Write'): self.assertIn(f'{t}(/{RA.skills.posix(str(company))}/**)', allowed)
            self.assertEqual(args[args.index('--add-dir') + 1], str(company))
            self.assertIn(f'company: {company}/', args[args.index('--append-system-prompt') + 1])
            other = Path(self.tmp.name, 'agents', 'acme', 'ann'); (other / 'work').mkdir(parents=True)
            args, _ = self.svc.brain_args_env(spec(['website']), None, d, other, 'oat-token')
            self.assertNotIn('--add-dir', args); self.assertNotIn('company-brains', ' '.join(args)); self.assertFalse((other / 'work' / 'brain').exists())
            self.assertIsNone(self.svc.brain_access(None, ['second-brain']))
            with self.assertRaises(RA.GridError): self.svc.company_brain('..')
            # email: only in an agent, with the per-turn mail token Palverse minted and nothing else from skill_env
            mint = {'PALVERSE_API': 'https://palverse.io', 'PALVERSE_TOKEN_MAIL': 'pvs_t.s', 'PATH': '/evil'}
            args, env = self.svc.brain_args_env(spec(['email']), None, d, agent, 'oat-token', mint)
            self.assertEqual((env['PALVERSE_TOKEN_MAIL'], env['PALVERSE_API']), ('pvs_t.s', 'https://palverse.io')); self.assertNotEqual(env.get('PATH'), '/evil')
            self.assertTrue(any(a.startswith('Bash(python3 ') and a.endswith('/email/mail.py:*)') for a in args)); self.assertNotIn('pvs_t.s', args)
            args, env = self.svc.brain_args_env(spec(['email']), None, d, None, None, mint)  # not an agent: no mailbox
            self.assertNotIn('PALVERSE_TOKEN_MAIL', env); self.assertNotIn('mail.py', ' '.join(args))
            (agent / 'work' / 'AGENT.md').write_text('Always answer in Vietnamese.')
            args, _ = self.svc.brain_args_env(spec([]), None, d, agent, 'oat-token')
            self.assertIn('Always answer in Vietnamese.', args[args.index('--append-system-prompt') + 1]); self.assertNotIn('Website Builder', ' '.join(args))
            args, _ = self.svc.brain_args_env(spec(['shell', 'remote-chrome']), None, d)
            self.assertIn('Write', args[args.index('--tools') + 1].split(',')); self.assertIn('Bash', args)
            self.assertIn('Read(//opt/selenium-client/.env)', args[args.index('--disallowedTools') + 1:])
            # API-key instances: key only in the environment, a per-session config folder so --resume works
            args, env = self.svc.brain_args_env(spec([], 'token'), 'sk-test', d)
            self.assertEqual(env['ANTHROPIC_API_KEY'], 'sk-test'); self.assertEqual(env['CLAUDE_CONFIG_DIR'], str(d / 'claude-config')); self.assertNotIn('sk-test', args)
            with self.assertRaises(RA.GridError): self.svc.brain_args_env(spec([], 'token'), None, d)
            with self.assertRaises(RA.GridError): self.svc.brain_args_env(spec([], profile='brain_' + 'b' * 32), None, d)  # not set up on the host
            args, env = self.svc.brain_args_env(RA.brain_spec({'profile': None, 'auth': 'login', 'tools': []}), None, d)
            self.assertNotIn('CLAUDE_CONFIG_DIR', env)  # staff-level brain on the host login
            # Fireworks AI: Claude Code on Fireworks' Anthropic-compatible endpoint, its key as a Bearer token, the chosen model for every role
            fw = RA.brain_spec({'profile': 'brain_' + 'c' * 32, 'auth': 'token', 'type': 'fireworks', 'tools': []})
            self.assertEqual(fw['type'], 'fireworks')
            m = 'accounts/fireworks/models/qwen4-max'
            args, env = self.svc.brain_args_env(fw, 'fw_test', d, model=m)
            self.assertEqual((env['ANTHROPIC_BASE_URL'], env['ANTHROPIC_AUTH_TOKEN']), ('https://api.fireworks.ai/inference', 'fw_test'))
            self.assertEqual({env[k] for k in ('ANTHROPIC_DEFAULT_HAIKU_MODEL', 'ANTHROPIC_DEFAULT_SONNET_MODEL', 'ANTHROPIC_DEFAULT_OPUS_MODEL', 'CLAUDE_CODE_SUBAGENT_MODEL')}, {m})
            self.assertNotIn('ANTHROPIC_API_KEY', env); self.assertNotIn('fw_test', args); self.assertEqual(env['CLAUDE_CONFIG_DIR'], str(d / 'claude-config'))
            self.assertIn('WebSearch', args[args.index('--disallowedTools') + 1:])  # Fireworks has no server-side web search
            box_env = Path(self.tmp.name, 'fw.env'); RA.sandbox_cmd('x', ['claude'], env, d, [], box_env)  # the sandbox gets the same variables
            self.assertIn('ANTHROPIC_AUTH_TOKEN=fw_test', box_env.read_text()); self.assertIn(f'ANTHROPIC_DEFAULT_HAIKU_MODEL={m}', box_env.read_text())
            for key, model in ((None, m), ('fw_test', ''), ('fw_test', 'opus'), ('fw_test', 'accounts/other/models/x')):
                with self.assertRaises(RA.GridError): self.svc.brain_args_env(fw, key, d, model=model)
            self.assertTrue(RA.model_ok(m, fireworks=True)); self.assertFalse(RA.model_ok('', fireworks=True)); self.assertFalse(RA.model_ok(m))
            for bad in ({'auth': 'login'}, {'auth': 'credentials_file'}):
                with self.assertRaises(RA.GridError): RA.brain_spec({'profile': 'brain_' + 'c' * 32, 'type': 'fireworks', 'tools': [], **bad})
        for bad in ({'profile': '../x', 'auth': 'login'}, {'profile': None, 'auth': 'credentials_file'}, {'profile': 'brain_' + 'a' * 32, 'auth': 'login', 'tools': ['root']}):
            with self.assertRaises(RA.GridError): RA.brain_spec(bad)

    def test_restart_marks_running_sessions_stopped(self):
        self.svc.claude.insert_one({'_id': 'ra_aaaaaaaaaaaa', 'id': 'ra_aaaaaaaaaaaa', 'tenant': 'palverse', 'title': 't', 'status': 'running', 'created': 1, 'updated': 1})
        again = RA.RemoteAgents(self.tmp.name, grid=self.grid, claude_bin=str(self.bin), db=self.mdb)
        self.assertEqual(again.row('ra_aaaaaaaaaaaa')['status'], 'stopped')


    async def test_workspace_skills_install_from_the_agents_workspace_and_reach_its_turns(self):
        work = self.svc.agent_dir('northwind', 'wren', create=True) / 'work'
        src = work / 'skills' / 'weekly-report'; src.mkdir(parents=True)
        (src / 'SKILL.md').write_text('---\nname: weekly-report\ndescription: Writes the weekly report.\n---\nRun {dir}/r.py')
        (src / 'palverse.json').write_text(json.dumps({'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/r.py:*)']})); (src / 'r.py').write_text('print(1)')
        post = lambda o: self.svc.tenant_skills('northwind', Request({'tenant': 'northwind', 'staff': 'wren', **o}))
        for bad in ('../x', '/etc', 'skills/../../..'):
            self.assertEqual((await post({'path': bad})).status_code, 400)
        self.assertEqual((await self.svc.tenant_skills('other', Request({'tenant': 'northwind', 'staff': 'wren', 'path': 'skills/weekly-report'}))).status_code, 404)
        got = data(await post({'path': 'skills/weekly-report'}))
        self.assertEqual(got['id'], 'ws-weekly-report')
        self.assertEqual([x['id'] for x in data(await self.svc.tenant_skills('northwind', GetReq()))['skills']], ['ws-weekly-report'])
        self.assertEqual(data(await self.svc.tenant_skills('acme', GetReq()))['skills'], [])  # never another workspace's
        spec = RA.brain_spec({'profile': None, 'auth': 'token', 'tools': ['ws-weekly-report']})
        d = Path(self.tmp.name, 'sess2'); d.mkdir()
        args, _ = self.svc.brain_args_env(spec, 'k', d, work.parent, None)
        allowed = args[args.index('--allowedTools') + 1:args.index('--disallowedTools')]
        self.assertTrue(any(a.endswith('/tenant-skills/northwind/weekly-report/r.py:*)') for a in allowed))
        other = self.svc.agent_dir('acme', 'wren', create=True)
        args, _ = self.svc.brain_args_env(spec, 'k', d, other, None)  # the same id in another workspace: nothing
        self.assertFalse(any('weekly-report' in a for a in args))
        self.assertEqual([m for m, _ in self.svc.skill_mounts('northwind') if 'tenant-skills' in m], [str(self.svc.tenant_skills_root / 'northwind')])
        self.assertEqual(data(await self.svc.tenant_skill_delete('northwind', 'weekly-report')), {'ok': True})
        self.assertEqual((await self.svc.tenant_skill_delete('northwind', 'weekly-report')).status_code, 404)


class KeepFilesTests(unittest.TestCase):
    def test_only_workspace_files_are_kept(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); work = t / 'work'; (work / 'images').mkdir(parents=True); sd = t / 'session'; sd.mkdir()
            (work / 'images' / 'a b.jpg').write_bytes(b'JPG'); (work / 'empty.txt').write_bytes(b''); (t / 'secret.txt').write_text('no')
            try: (work / 'link.txt').symlink_to(t / 'secret.txt')
            except OSError: pass
            reply = ('Here it is.\n[[send: images/a b.jpg]]\n[[send: ../secret.txt]]\n[[send: /etc/passwd]]\n[[send: link.txt]]\n'
                     '[[send: empty.txt]]\n[[send: missing.png]]\n[[send: images/a b.jpg]]')
            RA.keep_files(sd, 3, reply, work)
            self.assertEqual(sorted(f.name for f in (sd / 'turn-3-files').iterdir()), ['0-a-b.jpg'])
            RA.keep_files(sd, 3, 'no files', work); self.assertFalse((sd / 'turn-3-files').exists())


class WorkspaceMcpTests(unittest.TestCase):
    def test_only_well_formed_servers_pass(self):
        good = {'url': 'https://brain.kymo.ai/mcp', 'headers': {'Authorization': 'Bearer abc'}}
        servers = {'kymo': good, 'open': {'url': 'https://x.example/mcp'}, 'buffer': good, 'BadName': good,
                   'plain': {'url': 'http://x.example/mcp'}, 'query': {'url': 'https://x.example/mcp?k=1'},
                   'hdr': {'url': 'https://x.example/mcp', 'headers': {'X: y': 'z'}}, 'nl': {'url': 'https://x.example/mcp', 'headers': {'A-B': 'a\nb'}}}
        out = RA.workspace_mcp(servers, {'buffer'})
        self.assertEqual(sorted(out), ['kymo', 'open'])
        self.assertEqual(out['kymo'], {'type': 'http', 'url': 'https://brain.kymo.ai/mcp', 'headers': {'Authorization': 'Bearer abc'}})
        self.assertEqual(RA.workspace_mcp('nope'), {})

if __name__ == '__main__':
    unittest.main()
