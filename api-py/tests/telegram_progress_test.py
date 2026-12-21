"""A Telegram turn shows only the typing indicator while it works: no step-by-step progress messages in the chat."""
import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import staff_wiring as sw


class ProgressTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_typing_and_the_reply(self):
        for outcome in ('ok', 'failed', 'cancelled'):
            calls = []
            def telegram(token, method, params, timeout=20, **kw):
                calls.append((method, params))
                return {'message_id': len(calls)}
            async def run(app, ctx):
                self.assertNotIn('progress', ctx)
                await asyncio.sleep(0)
                if outcome == 'cancelled': raise asyncio.CancelledError()
                if outcome == 'failed': raise sw.WiringError(500, 'Test error')
                return 'Final answer'
            convo = SimpleNamespace(find_one=AsyncMock(return_value={}), update_one=AsyncMock())
            app = SimpleNamespace(db=SimpleNamespace(staff_convos=convo), dec_key=lambda x: x, execution_report=AsyncMock())
            wire = {'id': 'w', 'tenant_id': 't', 'staff': 'agent', 'channel': {'token_enc': 'test'}}
            ctx = {'wire': wire, 'conv_id': 'c', 'state': {}, 'text': 'test', 'chat_id': '99'}
            with patch.object(sw, 'tg_call', telegram), patch.object(sw, 'reply_footer', AsyncMock(return_value='')):
                await sw.work(app, wire, sw.TelegramBot(), SimpleNamespace(run=run), ctx)
            self.assertIn('sendChatAction', [m for m, _ in calls])
            messages = [(m, p) for m, p in calls if m != 'sendChatAction']
            self.assertEqual(len(messages), 1, messages)  # the reply (or the error / stopped note), nothing else
            self.assertEqual(messages[0][0], 'sendMessage')
            self.assertNotIn('In progress', messages[0][1]['text'])
            self.assertFalse([m for m, _ in calls if m.startswith('deleteMessage')])
            if outcome == 'ok': self.assertEqual(messages[0][1]['text'], 'Final answer')


if __name__ == '__main__':
    unittest.main()
