"""Composio for agents (composio.py, tool_accounts routes): the key is checked and stored encrypted, the workspace's session is
made once and reused, each turn gets the MCP server with the key, a session Composio forgot is replaced when making a sign-in
link, apps of another workspace cannot be disconnected, and the Connections API answers. A fake Composio, in-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/composio_test.py"""
import json, os, sys, types, unittest; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import composio as CP
import tool_accounts as TA

KEY = 'ak_test_' + 'x' * 24


class Resp:
    def __init__(s, code, body): s.status_code, s.body = code, json.dumps(body).encode()


def app():
    db = AsyncMongoMockClient()['t']
    return types.SimpleNamespace(db=db, VMK=db.vm_keys, enc_key=lambda v: 'E:' + v, dec_key=lambda v: v[2:], J=Resp, BASE='https://palverse.io', mail_cfg=lambda: {},
                                 vm_img_key=lambda k: (None, None, False, 'openai'))


class ComposioTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls, self.old, self.sessions, self.forget = [], CP.http, 0, False
        self.accounts = [{'id': 'ca_gmail1', 'toolkit': {'slug': 'gmail'}, 'status': 'ACTIVE', 'created_at': '2026-12-12T00:00:00Z'}]
        def http(key, method, path, body=None, query=None):
            self.calls.append((method, path, body, query))
            if key != KEY: raise CP.ComposioError(400, 'Composio did not accept the API key.')
            if path == '/toolkits':
                return {'items': [{'slug': 'gmail', 'name': 'Gmail', 'meta': {'logo': 'https://logos/gmail.png', 'description': 'Mail'}},
                                  {'slug': 'old', 'name': 'Old', 'deprecated': True}, {'slug': 'BAD SLUG', 'name': 'x'},
                                  {'slug': 'slack', 'name': 'Slack', 'meta': {'logo': 'javascript:alert(1)'}}]}
            if path == '/tool_router/session':
                self.sessions += 1
                return {'session_id': f'trs_{self.sessions}', 'mcp': {'type': 'http', 'url': f'https://backend.composio.dev/tool_router/trs_{self.sessions}/mcp'}}
            if path.endswith('/link'):
                if self.forget and path.startswith('/tool_router/session/trs_1/'): raise CP.ComposioError(404, 'Composio: session not found')
                return {'redirect_url': 'https://connect.composio.dev/link/abc', 'connected_account_id': 'ca_new'}
            if path == '/connected_accounts': return {'items': self.accounts if query['user_ids'] == 'pv_acme' else []}
            if method == 'DELETE' and path.startswith('/connected_accounts/'): return {'success': True}
            raise AssertionError(path)
        CP.http = http
        self.old_warm = CP.warm
        async def no_warm(A, T): return None  # the catalog lookup after a key is saved: composio_catalog_test covers it
        CP.warm = no_warm

    def tearDown(self): CP.http, CP.warm = self.old, self.old_warm

    async def test_key_session_and_turn_server(self):
        A = app()
        self.assertEqual(await CP.server(A, 'acme'), {})  # not connected: no server, no call
        with self.assertRaises(CP.ComposioError): await CP.save_key(A, 'acme', 'ak_wrong_' + 'y' * 20, 'o@x', TA.hint)
        await CP.save_key(A, 'acme', KEY, 'o@x', TA.hint)
        row = await A.db.tool_accounts.find_one({'tenant_id': 'acme', 'tool': 'composio'})
        self.assertEqual(row['key_enc'], 'E:' + KEY)
        s1 = await CP.server(A, 'acme'); s2 = await CP.server(A, 'acme')
        self.assertEqual(s1, {'composio': {'url': 'https://backend.composio.dev/tool_router/trs_1/mcp', 'headers': {'x-api-key': KEY}}})
        self.assertEqual(s1, s2); self.assertEqual(self.sessions, 1)  # reused
        body = next(c[2] for c in self.calls if c[1] == '/tool_router/session')
        self.assertEqual(body, {'user_id': 'pv_acme', 'manage_connections': {'enable': True, 'callback_url': 'https://palverse.io/?composio=connected'}})
        await CP.save_key(A, 'acme', KEY, 'o@x', TA.hint)  # a new key forgets the session
        await CP.server(A, 'acme'); self.assertEqual(self.sessions, 2)

    async def test_agent_apps_session(self):  # Agent Settings → Tools: an agent gets only its ticked apps
        A = app(); await CP.save_key(A, 'acme', KEY, 'o@x', TA.hint)
        self.assertEqual(await CP.server(A, 'acme', []), {})  # no apps ticked: no Composio server
        s1 = await CP.server(A, 'acme', ['slack', 'gmail']); s2 = await CP.server(A, 'acme', ['gmail', 'slack'])
        self.assertEqual(s1, s2); self.assertEqual(self.sessions, 1)  # the same list (any order): one session, reused
        body = [c[2] for c in self.calls if c[1] == '/tool_router/session'][-1]
        self.assertEqual(body['toolkits'], {'enable': ['gmail', 'slack']})
        await CP.server(A, 'acme', ['gmail']); self.assertEqual(self.sessions, 2)  # another list: its own session
        await CP.server(A, 'acme'); self.assertEqual(self.sessions, 3)  # none saved: every app, the workspace session
        self.assertNotIn('toolkits', [c[2] for c in self.calls if c[1] == '/tool_router/session'][-1])
        with self.assertRaises(CP.ComposioError): CP.clean_apps(['../x'])

    async def test_bad_mcp_url_is_refused(self):
        A = app(); await CP.save_key(A, 'acme', KEY, 'o@x', TA.hint)
        old = CP.http
        CP.http = lambda key, method, path, body=None, query=None: {'session_id': 's', 'mcp': {'url': 'https://x.dev/mcp?user=1'}} if path == '/tool_router/session' else old(key, method, path, body, query)
        with self.assertRaises(CP.ComposioError): await CP.session(A, 'acme')
        self.assertEqual(await CP.server(A, 'acme'), {})  # a turn goes on without Composio

    async def test_apps_link_and_disconnect(self):
        A = app(); await CP.save_key(A, 'acme', KEY, 'o@x', TA.hint)
        tk = await CP.toolkits(A, 'acme', 'gm<ail>')
        self.assertEqual([t['slug'] for t in tk], ['gmail', 'slack']); self.assertEqual(tk[1]['logo'], '')  # deprecated, odd slugs, unsafe logos out
        self.assertEqual(self.calls[-1][3]['search'], 'gmail')
        await CP.session(A, 'acme'); self.forget = True
        self.assertEqual(await CP.link(A, 'acme', 'Gmail'), 'https://connect.composio.dev/link/abc')
        self.assertEqual(self.sessions, 2)  # the forgotten session was replaced once
        with self.assertRaises(CP.ComposioError): await CP.link(A, 'acme', '../x')
        self.assertEqual([a['toolkit'] for a in await CP.accounts(A, 'acme')], ['gmail'])
        await A.db.tool_accounts.insert_one({'tenant_id': 'other', 'tool': 'composio', 'key_enc': 'E:' + KEY, 'hint': '…'})
        with self.assertRaises(CP.ComposioError) as e: await CP.disconnect(A, 'other', 'ca_gmail1')  # acme's app
        self.assertEqual(e.exception.code, 404)
        self.assertEqual(await CP.disconnect(A, 'acme', 'ca_gmail1'), 'App disconnected.')
        self.assertIn(('DELETE', '/connected_accounts/ca_gmail1', None, None), self.calls)

    async def test_connections_api(self):
        A = app()
        api = lambda sub, method, body=None: TA.api(A, None, sub, method, body or {}, 'acme', 'alex', 'o@x', True)
        st = json.loads((await api('/connections', 'GET')).body)['tools']['composio']
        self.assertEqual(st['state'], 'not_connected')
        with self.assertRaises(TA.ToolError): await api('/connections/composio/apps', 'GET')  # no key yet
        st = json.loads((await api('/connections/composio', 'PUT', {'key': KEY})).body)['tools']['composio']
        self.assertEqual(st['state'], 'connected'); self.assertTrue(st['apps'])
        self.assertTrue((await TA.workspace_ok(A, 'acme'))['composio'])
        self.assertEqual(json.loads((await api('/connections/composio/apps', 'GET')).body)['apps'][0]['id'], 'ca_gmail1')
        self.assertEqual(json.loads((await api('/connections/composio/link', 'POST', {'toolkit': 'slack'})).body)['url'], 'https://connect.composio.dev/link/abc')
        self.assertEqual(json.loads((await api('/connections/composio/toolkits', 'POST', {'q': ''})).body)['toolkits'][0]['name'], 'Gmail')
        self.assertEqual(json.loads((await api('/connections/composio/apps/ca_gmail1', 'DELETE')).body)['note'], 'App disconnected.')
        await api('/connections/composio', 'DELETE')
        self.assertIsNone(await A.db.tool_accounts.find_one({'tenant_id': 'acme', 'tool': 'composio'}))


    async def test_agent_connect_app(self):  # manage.py connect-app SLUG: the sign-in link, and the app ticked for the agent
        import agent_manage as AM
        A = app(); saved = []
        old = AM.wiring
        async def wiring(A_, T, staff, sub, method, body, who): saved.append((staff, sub, method, body)); return {}
        AM.wiring = wiring
        try:
            with self.assertRaises(AM.ManageError) as e: await AM.connect_app(A, 'acme', 'ann', {}, 'googledrive', 'o@x')
            self.assertEqual(e.exception.code, 409)  # no Composio key yet
            await CP.save_key(A, 'acme', KEY, 'o@x', TA.hint)
            r = await AM.connect_app(A, 'acme', 'ann', {'tools': ['email', 'agent-tools'], 'apps': ['gmail']}, 'googledrive', 'o@x')
            self.assertEqual((r['sign_in_url'], r['ticked']), ('https://connect.composio.dev/link/abc', True))
            self.assertEqual(saved, [('ann', '/tools', 'PUT', {'tools': ['email'], 'apps': ['gmail', 'googledrive']})])
            r = await AM.connect_app(A, 'acme', 'ann', {'tools': ['composio']}, 'slack', 'o@x')  # every app already: nothing to tick
            self.assertTrue(r['ticked']); self.assertEqual(len(saved), 1)
        finally: AM.wiring = old

    async def test_onboarding_drive_sign_in_link(self):  # Onboarding → Tools: Google Drive not connected -> its sign-in link, nothing saved
        import onboarding as OB
        A = app(); await CP.save_key(A, 'acme', KEY, 'o@x', TA.hint)
        old = OB.state
        drive = {'id': 'googledrive', 'name': 'Google Drive', 'kind': 'app', 'ready': False, 'needs': None}
        async def state(A_, T, email, role): return {'guide': {'boss': 'boss', 'steps': [{'done': True}, {'done': True}], 'tools': [drive]}}
        OB.state = state
        try:
            self.assertEqual(await OB.set_tool(A, 'acme', 'o@x', 'owner', {'tool': 'googledrive'}), (200, {'link': 'https://connect.composio.dev/link/abc', 'app': 'googledrive'}))
            drive['needs'] = 'composio'
            code, body = await OB.set_tool(A, 'acme', 'o@x', 'owner', {'tool': 'googledrive'}); self.assertEqual((code, body['needs']), (409, 'composio'))
        finally: OB.state = old
        self.assertIn('5 files', OB.task_for('googledrive', 'Google Drive')); self.assertEqual(OB.task_for('google_drive', 'Google Drive'), OB.DRIVE_TASK)
        # every app of the catalog (but the workspace mailbox) has its own first task, ending with the sign-in line
        for _, group in CP.CATALOG:
            for name, *_ in group:
                if name == 'Mailbox (IMAP/SMTP)': continue
                t = OB.task_for('x-' + name.lower(), name)
                self.assertTrue(t.endswith(f'If {name} is not connected yet, send me the link to connect it.') and 'Use ' + name not in t, (name, t))
        self.assertIn('need a reply', OB.task_for('gmail', 'gmail')); self.assertIn('screenshot', OB.task_for('browser', 'Browser'))
        self.assertIn('one thing worth my attention', OB.task_for('zoho', 'Zoho'))

if __name__ == '__main__': unittest.main()
