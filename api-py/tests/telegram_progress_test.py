"""Exercise turn-local Telegram notifications with no network calls."""
import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import staff_wiring as sw


class ProgressTest(unittest.IsolatedAsyncioTestCase):
    async def test_reused_session_and_private_output(self):
        calls = []
        def telegram(token, method, params, timeout):
            calls.append((method, params))
            return {'message_id': len(calls)}
        with patch.object(sw, 'tg_call', telegram):
            progress = sw.TelegramProgress(lambda: 'test', 'room')
            progress.update([{'kind':'tool','name':'Read'}, {'kind':'result'}, {'kind':'prompt'},
                             {'kind':'thinking','text':'secret'}, {'kind':'tool','name':'Shell','input':'secret'},
                             {'kind':'tool_result','text':'secret'}, {'kind':'text','text':'secret'}])
            await progress.sender
            progress.update([{'kind':'tool','name':'secret'}])
            await progress.sender
            await progress.clear()
        self.assertNotIn('secret', str(calls))
        self.assertNotIn('Reading a file', str(calls))
        self.assertIn('2. Running a command', calls[0][1]['text'])
        self.assertTrue(calls[0][1]['disable_notification'])
        self.assertEqual(calls[-1], ('deleteMessages', {'chat_id':'room','message_ids':[1,2]}))

    async def test_delivery_order_and_cleanup(self):
        for outcome in ('ok', 'failed', 'cancelled', 'notification unavailable'):
            calls = []
            def telegram(token, method, params, timeout=20):
                calls.append((method,params))
                if outcome == 'notification unavailable' and params.get('disable_notification'):
                    raise OSError()
                return {'message_id':len(calls)}
            async def run(app, ctx):
                progress = ctx['progress']
                progress.update([{'kind':'tool', 'name':'WebSearch'}])
                await progress.sender
                if outcome == 'cancelled': raise asyncio.CancelledError()
                if outcome == 'failed': raise sw.WiringError(500,'Test error')
                return 'Final answer'
            convo = SimpleNamespace(find_one=AsyncMock(return_value={}),update_one=AsyncMock())
            app = SimpleNamespace(db=SimpleNamespace(staff_convos=convo),dec_key=lambda x:x,execution_report=AsyncMock())
            wire = {'id':'w','tenant_id':'t','staff':'agent','channel':{'token_enc':'test'}}
            ctx = {'wire':wire,'conv_id':'c','state':{},'text':'test','chat_id':'99'}
            with patch.object(sw,'tg_call',telegram), patch.object(sw,'reply_footer',AsyncMock(return_value='')):
                await sw.work(app,wire,sw.TelegramBot(),SimpleNamespace(run=run),ctx)
            messages = [(m,p) for m,p in calls if m != 'sendChatAction']
            self.assertEqual(messages[1][0],'sendMessage')
            if outcome in ('ok','notification unavailable'):
                self.assertEqual(messages[1][1]['text'],'Final answer')
            if outcome == 'notification unavailable':
                self.assertEqual(len(messages),2)
            else:
                self.assertEqual(messages[2],('deleteMessage',{'chat_id':'99','message_id':calls.index(messages[0])+1}))
            self.assertNotIn('progress',ctx)


if __name__ == '__main__':
    unittest.main()
