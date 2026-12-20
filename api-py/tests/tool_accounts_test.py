"""Tool connections (tool_accounts.py): status for customer vs Palverse workspaces, connecting and disconnecting Buffer,
AI keys from the Brain Pool, ElevenLabs and per-agent mailboxes, mailbox sign-in refresh. In-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/tool_accounts_test.py"""
import base64, json, os, re, sys, types, unittest; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import tool_accounts as TA
import mcp_pool as MP


def app():
    db = AsyncMongoMockClient()['t']
    A = types.SimpleNamespace(db=db, VMK=db.vm_keys, BASE='https://palverse.io', enc_key=lambda v: 'E:' + v, dec_key=lambda v: v[2:],
                              VM_PROV={'openai': {'model': 'gpt-5-mini'}, 'gemini': {'model': 'gemini-3.8-flash'}}, mail_cfg=lambda: {},
                              J=lambda code, body: (code, body), checked=[], VM_MOD=re.compile(r'[a-z0-9][a-z0-9.\-:]{2,80}'))
    A.vm_llm = lambda prov, key, model: A.checked.append((prov, key, model))
    def vm_models(prov, key):
        if not key.endswith('good'): raise ValueError('HTTP 401')
        return ['m']
    A.vm_models = vm_models
    def vm_img_key(k):
        i = (k or {}).get('img') or {}
        return (i['key'][2:], i.get('model'), False, i.get('provider') or 'openai') if i.get('key') else (None, None, False, 'openai')
    A.vm_img_key = vm_img_key
    return A


class ToolAccountsTest(unittest.IsolatedAsyncioTestCase):
    async def test_status_customer_and_ours(self):
        A = app()
        own = await TA.status(A, 'acme', 'alex', True)
        self.assertEqual({k: v['state'] for k, v in own.items()},
                         {'buffer': 'not_connected', 'email': 'not_connected', 'drive': 'not_connected', 'airtable': 'not_connected', 'supabase': 'not_connected', 'composio': 'not_connected', 'remote-chrome': 'free'})
        ours = await TA.status(A, 'palverse', 'alex', False)
        self.assertEqual(ours['buffer']['state'], 'palverse'); self.assertEqual(ours['remote-chrome']['state'], 'free')  # Palverse runs it for every workspace: nothing to connect



    async def test_buffer_and_speech(self):
        A = app()
        def list_tools(url, h):
            if h['Authorization'] != 'Bearer buf-key-1234567890': raise PermissionError('')
            return []
        old = MP.list_tools; MP.list_tools = list_tools
        try:
            with self.assertRaises(TA.ToolError): await TA.connect(A, 'acme', None, 'buffer', {'key': 'wrong-key-123456789'}, 'o@x')
            await TA.connect(A, 'acme', None, 'buffer', {'key': 'buf-key-1234567890'}, 'o@x')
        finally: MP.list_tools = old
        self.assertEqual(await TA.buffer_server(A, 'acme'), {'buffer': {'url': TA.BUFFER_MCP, 'headers': {'Authorization': 'Bearer buf-key-1234567890'}}})
        self.assertEqual(await TA.buffer_server(A, 'other'), {})
        await TA.disconnect(A, 'acme', None, 'buffer')
        self.assertEqual(await TA.buffer_server(A, 'acme'), {})

    async def test_email_password_and_custom(self):
        A = app(); calls = []
        old = TA.login_check
        def check(box, user, pw):
            calls.append((box['imap'], box['smtp_port'], box['tls'], user, pw))
            if pw == 'nope': raise TA.ToolError(400, 'The mail server did not accept this address and password (reading mail).')
        TA.login_check = check
        try:
            with self.assertRaises(TA.ToolError): await TA.connect(A, 'acme', 'alex', 'email', {'provider': 'yahoo', 'address': 'a@yahoo.com', 'password': 'nope'}, 'o@x')
            await TA.connect(A, 'acme', 'alex', 'email', {'provider': 'google', 'address': 'alex@gmail.com', 'password': 'app pass', 'send': True, 'name': 'Alex'}, 'o@x')
            with self.assertRaises(TA.ToolError): await TA.connect(A, 'acme', 'max', 'email', {'provider': 'custom', 'address': 'm@ex.com', 'password': 'p', 'imap': '', 'smtp': 'smtp.ex.com'}, 'o@x')
            await TA.connect(A, 'acme', 'max', 'email', {'provider': 'custom', 'address': 'm@ex.com', 'password': 'p', 'imap': 'mail.ex.com', 'imap_port': 993, 'smtp': 'mail.ex.com', 'smtp_port': 587}, 'o@x')
        finally: TA.login_check = old
        self.assertEqual(calls[1], ('imap.gmail.com', 465, 'ssl', 'alex@gmail.com', 'app pass'))
        self.assertEqual(calls[-1][:3], ('mail.ex.com', 587, 'starttls'))
        boxes = await TA.mail_boxes(A, 'acme')
        self.assertEqual(set(boxes), {'alex', 'max'})
        self.assertTrue(boxes['alex']['agent_send_enabled'] and boxes['alex']['acct']); self.assertFalse(boxes['max']['agent_send_enabled'])
        self.assertEqual(boxes['alex']['pass_enc'], 'E:app pass')
        st = await TA.status(A, 'acme', 'alex', True)
        self.assertEqual(st['email']['state'], 'connected'); self.assertIn('sends freely', st['email']['detail'])
        self.assertEqual((await TA.status(A, 'acme', 'nobody', True))['email']['state'], 'not_connected')
        await TA.disconnect(A, 'acme', 'alex', 'email')
        self.assertEqual(set(await TA.mail_boxes(A, 'acme')), {'max'})

    async def test_mail_signin_refresh(self):
        A = app()
        old_cfg, old_post = TA.oauth_cfg, TA.token_post
        TA.oauth_cfg = lambda: {'microsoft': {'client_id': 'c', 'client_secret': 's'}}
        posts = []
        TA.token_post = lambda url, body: posts.append(body) or {'access_token': 'new-access', 'expires_in': 3600}
        try:
            url = await TA.start_oauth(A, 'acme', 'alex', {'provider': 'microsoft', 'send': True}, 'o@x')
            self.assertIn('IMAP.AccessAsUser.All', url); self.assertIn('code_challenge=', url)
            with self.assertRaises(TA.ToolError): await TA.start_oauth(A, 'acme', 'alex', {'provider': 'google'}, 'o@x')  # not set up
            await TA.macc(A).insert_one({'tenant_id': 'acme', 'staff': 'alex', 'provider': 'microsoft', 'address': 'a@outlook.com', 'imap': 'outlook.office365.com', 'imap_port': 993,
                                         'smtp': 'smtp-mail.outlook.com', 'smtp_port': 587, 'tls': 'starttls', 'oauth': {'access_enc': 'E:old', 'refresh_enc': 'E:r1', 'expires': 0}})
            box = await TA.ready(A, (await TA.mail_boxes(A, 'acme'))['alex'])
            self.assertEqual(box['_token'], 'new-access'); self.assertEqual(posts[0]['refresh_token'], 'r1')
            again = await TA.ready(A, (await TA.mail_boxes(A, 'acme'))['alex'])  # stored: no second refresh
            self.assertEqual((again['_token'], len(posts)), ('new-access', 1))
        finally: TA.oauth_cfg, TA.token_post = old_cfg, old_post
        claims = base64.urlsafe_b64encode(json.dumps({'email': 'a@outlook.com'}).encode()).decode().rstrip('=')
        self.assertEqual(TA.id_email(f'h.{claims}.s'), 'a@outlook.com'); self.assertEqual(TA.id_email('junk'), '')

    async def test_email_sender_name_and_send_mode(self):
        A = app(); A.MSET = A.db.mail_settings
        A.mail_name_check = lambda n: ['is ALL CAPS'] if n.isupper() else []
        async def mail_settings(T, bid, box):
            d = await A.MSET.find_one({'tenant_id': T, 'staff': bid}) or {}
            return {'from_name': d.get('from_name') or box.get('name') or bid, 'send_mode': d.get('send_mode') or 'off'}
        A.mail_settings = mail_settings
        old = TA.login_check; TA.login_check = lambda *a: None
        try:
            with self.assertRaises(TA.ToolError):  # a bad name fails before the login test
                await TA.connect(A, 'acme', 'alex', 'email', {'provider': 'hostinger', 'address': 'a@acme.com', 'password': 'p', 'name': 'ALEX'}, 'o@x')
            await TA.connect(A, 'acme', 'alex', 'email', {'provider': 'hostinger', 'address': 'a@acme.com', 'password': 'p', 'name': 'Alex from Acme', 'send_mode': 'approve'}, 'o@x')
        finally: TA.login_check = old
        st = (await TA.status(A, 'acme', 'alex', True))['email']
        self.assertEqual((st['from_name'], st['send_mode']), ('Alex from Acme', 'approve')); self.assertIn('asks before each send', st['detail'])
        with self.assertRaises(TA.ToolError): await TA.mail_prefs(A, 'acme', 'alex', {'from_name': 'Alex', 'send_mode': 'sometimes'}, 'o@x')
        with self.assertRaises(TA.ToolError): await TA.mail_prefs(A, 'acme', 'nobody', {'from_name': 'Alex', 'send_mode': 'on'}, 'o@x')
        code, r = await TA.api(A, None, '/connections/email/settings', 'PUT', {'from_name': 'Alex Nguyen', 'send_mode': 'on'}, 'acme', 'alex', 'o@x', True)
        self.assertEqual(code, 200)
        self.assertEqual((r['tools']['email']['from_name'], r['tools']['email']['send_mode']), ('Alex Nguyen', 'on'))
        self.assertTrue((await TA.mail_boxes(A, 'acme'))['alex']['agent_send_enabled'])

    def test_xoauth_string(self):
        self.assertEqual(TA.xoauth('a@b.co', 'tok'), 'user=a@b.co\x01auth=Bearer tok\x01\x01')


if __name__ == '__main__':
    unittest.main()
