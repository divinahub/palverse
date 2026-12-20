"""A Codex turn with an OpenAI API key is priced at OpenAI's prices (Codex reports no cost); a ChatGPT sign-in has no cost."""
import json, sys, tempfile, types, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import openai_prices as OP, remote_agents as RA


class OpenAIPriceTest(unittest.TestCase):
    def test_cost(self):  # gpt-6.1-terra: $1 input, $0.05 cached, $5 output per 1M; the cached part is inside input_tokens
        self.assertAlmostEqual(OP.cost('gpt-6.1-terra', 1000000, 900000, 10000), 0.1 + 0.045 + 0.05, places=6)
        self.assertAlmostEqual(OP.cost('gpt-6.1-terra-2026-10-01', 1000000, 0, 0), 1.0, places=6)  # a dated snapshot
        self.assertIsNone(OP.cost('some-new-model', 10, 0, 10))

    def run_turn(self, auth):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t); d = root / 'ra_1'; (d / 'codex/sessions/2026/12/19').mkdir(parents=True)
            (d / 'codex/sessions/2026/12/19/rollout-1.jsonl').write_text(json.dumps({'type': 'turn_context', 'payload': {'model': 'gpt-6.1-terra'}}) + '\n')
            (d / 'turn-1.jsonl').write_text('\n'.join(json.dumps(x) for x in (
                {'type': 'thread.started', 'thread_id': 'th'},
                {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'hi'}},
                {'type': 'turn.completed', 'usage': {'input_tokens': 1000000, 'cached_input_tokens': 900000, 'output_tokens': 10000}})) + '\n')
            host = types.SimpleNamespace(root=root, codex_home=lambda session: session / 'codex')
            RA.RemoteAgents.price_codex_turn(host, 'ra_1', 1, {'type': 'codex', 'auth': auth})
            return [e for e in RA.parse_events((d / 'turn-1.jsonl').read_text().splitlines()) if e['kind'] == 'result'][-1]

    def test_codex_turn_with_a_key_is_priced(self):
        r = self.run_turn('token')
        self.assertAlmostEqual(r['cost'], 0.195, places=6); self.assertEqual(r['model'], 'gpt-6.1-terra')

    def test_codex_turn_with_chatgpt_sign_in_has_no_cost(self):
        self.assertIsNone(self.run_turn('login')['cost'])


if __name__ == '__main__': unittest.main()
