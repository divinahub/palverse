"""What a Fireworks AI turn costs. Claude Code's own total_cost_usd prices every model as a Claude model, which is wrong (often
10x or more) for open models on Fireworks, so a Fireworks turn's cost is worked out here from its tokens.
USD per 1M tokens (input, cached input, output): Fireworks serverless Standard prices, fireworks.ai/pricing 2026-12-19. Keep them the
same as FW_GROUPS in api-py/staff_wiring.py (api-py/tests/fireworks_brain_test.py checks it)."""

PRICES = {
    'accounts/fireworks/models/deepseek-v4p1-flash': (0.30, 0.006, 1.20),
    'accounts/fireworks/models/deepseek-v4p1-flash-1214': (0.15, 0.003, 0.60),
    'accounts/fireworks/models/qwen4-max': (1.50, 0.075, 4.50),
    'accounts/fireworks/models/qwen3p8-max': (2.00, 0.25, 6.00),
    'accounts/fireworks/models/minimax-m3': (0.30, 0.06, 1.20),
    'accounts/fireworks/models/minimax-m4': (0.80, 0.05, 3.10),
    'accounts/fireworks/models/glm-5p3': (1.40, 0.26, 4.40),
    'accounts/fireworks/models/glm-5p3-flash': (0.15, 0.03, 0.50),
}


def is_fireworks(model): return isinstance(model, str) and model.startswith('accounts/fireworks/')


def _n(v): return v if isinstance(v, (int, float)) and v > 0 else 0


def cost(model, usage):
    """USD for these tokens of a Fireworks model: uncached input (cache writes too) at the input price, cache reads at the cached price,
    output at the output price. None for a model not priced here (better no figure than a wrong one)."""
    p = PRICES.get(model)
    if not p or not isinstance(usage, dict): return None
    fresh = _n(usage.get('input_tokens')) + _n(usage.get('cache_creation_input_tokens'))
    return round((fresh * p[0] + _n(usage.get('cache_read_input_tokens')) * p[1] + _n(usage.get('output_tokens')) * p[2]) / 1e6, 6)


def turn_cost(result, model):
    """A Claude Code result line's cost: its own figure, or for a Fireworks model the price of its tokens (modelUsage per model when
    there, so a background call on another model is priced as that model; else the turn's usage)."""
    mu = result.get('modelUsage') if isinstance(result.get('modelUsage'), dict) else {}
    if not (is_fireworks(model) or any(is_fireworks(m) for m in mu)): return result.get('total_cost_usd')
    if mu:
        total = 0.0
        for m, u in mu.items():
            c = cost(m, {'input_tokens': (u or {}).get('inputTokens'), 'cache_creation_input_tokens': (u or {}).get('cacheCreationInputTokens'),
                         'cache_read_input_tokens': (u or {}).get('cacheReadInputTokens'), 'output_tokens': (u or {}).get('outputTokens')})
            if c is None: return None
            total += c
        return round(total, 6)
    return cost(model, result.get('usage'))
