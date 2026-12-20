"""A turn's status line (Chat and Sessions footers): the result event carries the model, its context window and the context in use."""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import remote_agents as RA


class TurnStatusTest(unittest.TestCase):
    def test_claude_result_has_model_window_and_context(self):
        lines = [json.dumps(x) for x in (
            {'type': 'palverse_prompt', 'turn': 1, 'text': 'hello', 'ts': 1},
            {'type': 'system', 'subtype': 'init', 'model': 'claude-opus-5-5'},
            {'type': 'assistant', 'message': {'model': 'claude-opus-5-5', 'content': [{'type': 'text', 'text': 'one'}],
                                              'usage': {'input_tokens': 10, 'cache_creation_input_tokens': 2000, 'cache_read_input_tokens': 0, 'output_tokens': 5}}},
            {'type': 'assistant', 'message': {'model': 'claude-opus-5-5', 'content': [{'type': 'text', 'text': 'two'}],
                                              'usage': {'input_tokens': 20, 'cache_creation_input_tokens': 100, 'cache_read_input_tokens': 12000, 'output_tokens': 40}}},
            {'type': 'result', 'is_error': False, 'result': 'two', 'duration_ms': 3100, 'total_cost_usd': 0.01,
             'usage': {'input_tokens': 30, 'cache_creation_input_tokens': 2100, 'cache_read_input_tokens': 12000, 'output_tokens': 45},
             'modelUsage': {'claude-haiku-5-5': {'outputTokens': 3, 'contextWindow': 200000},
                            'claude-opus-5-5': {'outputTokens': 45, 'contextWindow': 1000000}}})]
        r = [e for e in RA.parse_events(lines) if e['kind'] == 'result'][0]
        self.assertEqual((r['model'], r['window'], r['context'], r['ms'], r['error']), ('claude-opus-5-5', 1000000, 12120, 3100, False))

    def test_without_model_usage(self):  # an older Claude Code: no window, the model from init
        lines = [json.dumps({'type': 'system', 'subtype': 'init', 'model': 'sonnet'}), json.dumps({'type': 'result', 'is_error': True, 'result': 'boom'})]
        r = RA.parse_events(lines)[-1]
        self.assertEqual(r['model'], 'sonnet'); self.assertNotIn('window', r); self.assertNotIn('context', r); self.assertTrue(r['error'])


class UserWordsTest(unittest.TestCase):  # Sessions shows the person's message, not Palverse's instructions (older turns)
    def test_words_and_name(self):
        import remote_agents as RA
        p = 'You are Alex · Business Owner, an AI staff member in Palverse. Messages reach you from Telegram bot.\n\n[Mai Tran · owner] open chrome\nand search'
        self.assertEqual(RA.user_words(p), 'open chrome\nand search')
        self.assertEqual(RA.user_words(p, True), 'Mai Tran')
        self.assertIsNone(RA.user_words('ping'))  # a session started in Sessions: its prompt is the message
        self.assertEqual(RA.show_of({'show': '  hi  '}), 'hi'); self.assertIsNone(RA.show_of({'show': 5}))
