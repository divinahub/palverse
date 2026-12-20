"""A Fireworks AI turn is priced from its tokens at Fireworks' prices, not Claude Code's total_cost_usd (which prices it as a Claude model)."""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import fireworks_prices as FP, remote_agents as RA

FLASH = 'accounts/fireworks/models/deepseek-v4p1-flash-1214'  # $0.15 input, $0.003 cached, $0.60 output per 1M


class FireworksPriceTest(unittest.TestCase):
    def test_turn_priced_from_its_tokens(self):
        lines = [json.dumps({'type': 'system', 'subtype': 'init', 'model': FLASH}), json.dumps(
            {'type': 'result', 'is_error': False, 'result': 'ok', 'total_cost_usd': 0.568,  # Claude Code's figure: ignored
             'usage': {'input_tokens': 20000, 'cache_creation_input_tokens': 3000, 'cache_read_input_tokens': 300000, 'output_tokens': 5400}})]
        r = RA.parse_events(lines)[-1]
        # 23k fresh x 0.15 + 300k cached x 0.003 + 5.4k out x 0.60 = 0.00345 + 0.0009 + 0.00324
        self.assertAlmostEqual(r['cost'], 0.00759, places=6); self.assertEqual(r['model'], FLASH)

    def test_model_usage_per_model(self):
        o = {'total_cost_usd': 9.9, 'modelUsage': {FLASH: {'inputTokens': 1000000, 'cacheReadInputTokens': 1000000, 'outputTokens': 1000000}}}
        self.assertAlmostEqual(FP.turn_cost(o, FLASH), 0.15 + 0.003 + 0.60, places=6)

    def test_unpriced_fireworks_model_shows_no_cost(self):  # better no figure than Claude's wrong one
        self.assertIsNone(FP.turn_cost({'total_cost_usd': 1.0, 'usage': {'input_tokens': 5}}, 'accounts/fireworks/models/not-listed'))

    def test_claude_turn_keeps_claude_codes_cost(self):
        self.assertEqual(FP.turn_cost({'total_cost_usd': 0.25, 'usage': {'input_tokens': 5}}, 'claude-opus-5-5'), 0.25)


if __name__ == '__main__': unittest.main()
