"""What an OpenAI turn costs with an OpenAI API key (a Codex brain signed in with a key; a ChatGPT sign-in is paid by the plan, no cost).
Codex reports tokens but no cost, so it is worked out here. USD per 1M tokens (input, cached input, output): OpenAI Standard tier,
short context, developers.openai.com/api/docs/pricing 2026-12-19 (gpt-5 / gpt-5-mini: their model pages; both shut down, kept for old
turns). Keep them the same as OPENAI_PRICES in api-py/direct_brain.py (api-py/tests/fireworks_brain_test.py checks it)."""
import re
from pathlib import Path

PRICES = {
    'gpt-6.3-astra': (8.00, 0.40, 40.00), 'gpt-6.2-astra': (8.00, 0.40, 40.00), 'gpt-6-astra': (10.00, 1.00, 50.00),
    'gpt-6.2-sol': (2.00, 0.10, 10.00), 'gpt-6.1-sol': (2.00, 0.10, 10.00), 'gpt-6-sol': (2.00, 0.20, 10.00),
    'gpt-6.1-terra': (1.00, 0.05, 5.00), 'gpt-6-luna': (0.10, 0.01, 0.50),
    'gpt-5.6-sol': (5.00, 0.50, 30.00), 'gpt-5.6-terra': (2.00, 0.20, 12.00), 'gpt-5.6-luna': (0.20, 0.02, 1.20),
    'gpt-5.5': (5.00, 0.50, 30.00), 'gpt-5.4': (2.50, 0.25, 15.00), 'gpt-5.4-mini': (0.75, 0.075, 4.50), 'gpt-5.4-nano': (0.20, 0.02, 1.25),
    'gpt-5.3-codex': (1.75, 0.175, 14.00), 'gpt-5.2': (1.75, 0.175, 14.00), 'gpt-5.1': (1.25, 0.125, 10.00),
    'gpt-5': (1.25, 0.125, 10.00), 'gpt-5-mini': (0.25, 0.025, 2.00),
}
SNAPSHOT = re.compile(r'-\d{4}-\d{2}-\d{2}$')  # gpt-6.1-terra-2026-10-01 is priced as gpt-6.1-terra


def price(model):
    return PRICES.get(model) or PRICES.get(SNAPSHOT.sub('', model)) if isinstance(model, str) else None


def cost(model, input_tokens, cached_tokens, output_tokens):
    """USD: the input tokens that were not cached at the input price, the cached ones at the cached price, output (reasoning included,
    as OpenAI counts it) at the output price. None for a model not priced here."""
    p = price(model)
    if not p: return None
    n = lambda v: v if isinstance(v, (int, float)) and v > 0 else 0
    cached = min(n(cached_tokens), n(input_tokens))
    return round(((n(input_tokens) - cached) * p[0] + cached * p[1] + n(output_tokens) * p[2]) / 1e6, 6)


MODEL_RE = re.compile(rb'"model"\s*:\s*"([A-Za-z0-9._:-]{1,80})"')


def codex_model(codex_home):
    """The model Codex used last in this CODEX_HOME: the newest session file's last "model" (Palverse runs Codex on its default model)."""
    try: newest = max(Path(codex_home).glob('sessions/**/rollout-*.jsonl'), key=lambda p: p.stat().st_mtime)
    except (ValueError, OSError): return None
    try:
        with open(newest, 'rb') as f:
            f.seek(0, 2); f.seek(max(0, f.tell() - 4_000_000)); tail = f.read()
    except OSError: return None
    found = MODEL_RE.findall(tail)
    return found[-1].decode() if found else None
