"""Email "Ask me each time": Palverse posts the email in the agent's Telegram chat with Approve / Reject buttons and only an
owner or admin who linked that chat can approve (staff_wiring.ask_approval / tap / hook / webhooks_migrate). No network.
Run: PV_SRV=api-py python api-py/tests/mail_approval_test.py"""
import asyncio, base64, json, os, sys, types, unittest; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import staff_wiring as SW

TOKEN = '123456:ABC'
TG = []
def fake_tg(token, method, params=None, timeout=20, *, upload=None):
    assert token == TOKEN
    TG.append((method, params or {}))
    return True


class Resp:
    def __init__(s, code, body): s.status_code, s.body = code, json.dumps(body).encode()
class Req:
    def __init__(s, data, headers): s.data, s.headers = data, headers


class MailApprovalTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        TG.clear(); SW.tg_call = fake_tg
        self.taps = []
        async def mail_approval_tap(T, staff, aid, ok, who):
            self.taps.append((T, staff, aid, ok, who)); return '✅ Approved by ' + who
        async def jbody(req, lim=8192): return req.data
        self.A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], J=Resp, jbody=jbody, OWNER_EMAIL='owner@pv.io', ORIGINS=('https://palverse.io',),
                                       enc_key=lambda s: 'enc:' + base64.b64encode(s.encode()).decode(), dec_key=lambda s: base64.b64decode(s[4:]).decode(),
                                       mail_approval_tap=mail_approval_tap)
        self.wire = {'id': 'sw_00000000000000bb', 'tenant_id': 'acme', 'staff': 'alex',
                     'channel': {'type': 'telegram_bot', 'mode': 'webhook', 'token_enc': self.A.enc_key(TOKEN), 'hook_hash': 'h'}}
        await self.A.db.staff_wiring.insert_one(dict(self.wire))
        await self.A.db.staff_convos.insert_one({'wid': self.wire['id'], 'chat_id': '555', 'paired_by': 'admin@acme.io', 'user': {'id': 7}})
        await self.A.db.memberships.insert_one({'tenant_id': 'acme', 'email': 'admin@acme.io', 'status': 'active', 'role': 'admin'})

    def cq(self, uid, data, first='Sam'):
        return {'id': 'cq1', 'data': data, 'from': {'id': uid, 'first_name': first}, 'message': {'message_id': 99, 'chat': {'id': 555}, 'text': '📧 Alex wants to send an email'}}

    async def test_buttons_go_to_linked_chats_only(self):
        self.assertTrue(await SW.ask_approval(self.A, self.wire['id'], '555', 'email text', 'ma_0123456789abcdef'))
        method, p = TG[-1]
        self.assertEqual(method, 'sendMessage')
        self.assertEqual([b['callback_data'] for b in p['reply_markup']['inline_keyboard'][0]], ['mail:ma_0123456789abcdef:ok', 'mail:ma_0123456789abcdef:no'])
        self.assertFalse(await SW.ask_approval(self.A, self.wire['id'], '999', 'x', 'ma_0123456789abcdef'))  # not a linked chat
        self.assertFalse(await SW.ask_approval(self.A, 'sw_nope', '555', 'x', 'ma_0123456789abcdef'))

    async def test_only_the_admin_who_linked_the_chat_can_approve(self):
        await SW.tap(self.A, self.wire, self.cq(8, 'mail:ma_0123456789abcdef:ok', 'Guest'))  # someone else in the chat
        self.assertEqual(self.taps, []); self.assertEqual(TG[-1][0], 'answerCallbackQuery'); self.assertTrue(TG[-1][1]['show_alert'])
        await SW.tap(self.A, self.wire, self.cq(7, 'mail:ma_0123456789abcdef:ok'))
        self.assertEqual(self.taps, [('acme', 'alex', 'ma_0123456789abcdef', True, 'Sam')])
        method, p = TG[-1]
        self.assertEqual(method, 'editMessageText'); self.assertTrue(p['text'].endswith('✅ Approved by Sam')); self.assertNotIn('reply_markup', p)
        await SW.tap(self.A, self.wire, self.cq(7, 'mail:ma_0123456789abcdef:no'))
        self.assertFalse(self.taps[-1][3])
        n = len(self.taps)
        await SW.tap(self.A, self.wire, self.cq(7, 'something:else'))
        self.assertEqual(len(self.taps), n); self.assertEqual(TG[-1][0], 'answerCallbackQuery')

    async def test_the_agent_resumes_after_a_tap(self):
        """After Approve / Reject the agent gets a turn in that chat with the result (after its current reply), and carries on."""
        started, old = [], (SW.resolve_brain, SW.context, SW.work, dict(SW.BRAINS))
        async def resolve_brain(A, w): return {**w, 'brain': {'type': 'fake'}}
        async def context(A, w, conv, msg): return {'notes': '', 'chat_id': msg.chat_id}
        async def work(A, w, ch, br, ctx): started.append(ctx)
        SW.resolve_brain, SW.context, SW.work = resolve_brain, context, work; SW.BRAINS['fake'] = object()
        try:
            key = (self.wire['id'], '555')
            busy = asyncio.get_running_loop().create_future(); SW.RUNS[key] = busy  # the agent is still replying
            job = asyncio.create_task(SW.resume_after_approval(self.A, self.wire, '555', 'sheet', '✅ Approved by Sam and applied.', 'Sam'))
            await asyncio.sleep(0.05); self.assertEqual(started, [])  # waits for the current reply
            busy.set_result(None); SW.RESUME_WAIT = 30
            old_sleep = asyncio.sleep
            await asyncio.wait_for(job, 10)
            await old_sleep(0)
            self.assertEqual(len(started), 1); t = started[0]['text']
            self.assertIn('Sam tapped Approve', t); self.assertIn('Google Sheet change', t); self.assertIn('Continue the task', t)
            await SW.resume_after_approval(self.A, self.wire, '555', 'mail', '✖️ Rejected by Sam. Not sent.', 'Sam'); await old_sleep(0)
            self.assertIn('do not make this email', started[-1]['text'])
            await SW.resume_after_approval(self.A, self.wire, '999', 'mail', '✅ x', 'Sam'); await old_sleep(0)  # not a linked chat
            self.assertEqual(len(started), 2)
        finally:
            SW.resolve_brain, SW.context, SW.work = old[:3]; SW.BRAINS.clear(); SW.BRAINS.update(old[3]); SW.RUNS.pop((self.wire['id'], '555'), None)

    async def test_webhook_receives_taps_and_old_bots_are_registered_again(self):
        await SW.webhooks_migrate(self.A)  # registered before button taps (no hook_v)
        method, p = TG[-1]
        self.assertEqual(method, 'setWebhook'); self.assertIn('callback_query', p['allowed_updates'])
        ch = (await self.A.db.staff_wiring.find_one({'id': self.wire['id']}))['channel']
        self.assertEqual(ch['hook_v'], SW.HOOK_V)
        n = len(TG); await SW.webhooks_migrate(self.A); self.assertEqual(len(TG), n)  # once only
        r = await SW.hook(self.A, Req({'update_id': 2, 'callback_query': self.cq(7, 'mail:ma_0123456789abcdef:ok')}, {'x-telegram-bot-api-secret-token': p['secret_token']}),
                          SW.HOOK + 'telegram_bot/' + self.wire['id'])
        self.assertEqual(r.status_code, 200)
        for _ in range(50):
            if self.taps: break
            await asyncio.sleep(0.01)
        self.assertEqual(self.taps[-1][2:4], ('ma_0123456789abcdef', True))


if __name__ == '__main__':
    unittest.main()
