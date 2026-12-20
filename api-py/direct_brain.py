"""Direct API brains: an agent answers through an AI provider's API with the workspace's own key, no agent host needed.

The simplest way to get agents talking right after an install (onboarding asks for one key). They chat from the conversation
log; they have no tools, files or browser (those need a Claude Code or Codex brain on the agent host).
Providers: Anthropic (official SDK) and OpenAI (its REST API). Google Gemini was removed 2026-12-20 (it stays in Video Maker). Errors are ValueError with a message safe to show."""
import json, urllib.error, urllib.request

PROVIDERS = {
    'anthropic': {'label': 'Anthropic (Claude)', 'models': ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5'],
                  'key_url': 'https://platform.claude.com/settings/keys', 'key_prefix': 'sk-ant-'},
    'openai': {'label': 'OpenAI', 'models': ['gpt-6.1-terra', 'gpt-6.3-astra', 'gpt-6-luna'], 'key_url': 'https://platform.openai.com/api-keys', 'key_prefix': 'sk-'},  # gpt-5 / gpt-5-mini were shut down (2026-12)
}
MAX_TOKENS, TIMEOUT = 16000, 180
# OpenAI, USD per 1M tokens (input, cached input, output): Standard tier, short context, developers.openai.com/api/docs/pricing
# 2026-12-19 (gpt-5 / gpt-5-mini: their model pages, both shut down; kept for old brains). The agent host prices Codex turns with
# the same numbers (sitebuilder/service/openai_prices.py; tests/fireworks_brain_test.py checks they match).
OPENAI_PRICES = {
    'gpt-6.3-astra': (8.00, 0.40, 40.00), 'gpt-6.2-astra': (8.00, 0.40, 40.00), 'gpt-6-astra': (10.00, 1.00, 50.00),
    'gpt-6.2-sol': (2.00, 0.10, 10.00), 'gpt-6.1-sol': (2.00, 0.10, 10.00), 'gpt-6-sol': (2.00, 0.20, 10.00),
    'gpt-6.1-terra': (1.00, 0.05, 5.00), 'gpt-6-luna': (0.10, 0.01, 0.50),
    'gpt-5.6-sol': (5.00, 0.50, 30.00), 'gpt-5.6-terra': (2.00, 0.20, 12.00), 'gpt-5.6-luna': (0.20, 0.02, 1.20),
    'gpt-5.5': (5.00, 0.50, 30.00), 'gpt-5.4': (2.50, 0.25, 15.00), 'gpt-5.4-mini': (0.75, 0.075, 4.50), 'gpt-5.4-nano': (0.20, 0.02, 1.25),
    'gpt-5.3-codex': (1.75, 0.175, 14.00), 'gpt-5.2': (1.75, 0.175, 14.00), 'gpt-5.1': (1.25, 0.125, 10.00),
    'gpt-5': (1.25, 0.125, 10.00), 'gpt-5-mini': (0.25, 0.025, 2.00),
}


def cost(provider, model, usage):
    """USD of one reply from its usage (input_tokens = not cached, cache_read_input_tokens = cached, output_tokens), for OpenAI;
    None for another provider or a model not priced here."""
    p = OPENAI_PRICES.get(model) if provider == 'openai' else None
    if not p or not usage: return None
    n = lambda k: usage.get(k) if isinstance(usage.get(k), (int, float)) and usage.get(k) > 0 else 0
    return round((n('input_tokens') * p[0] + n('cache_read_input_tokens') * p[1] + n('output_tokens') * p[2]) / 1e6, 6)


def default_model(provider): return PROVIDERS[provider]['models'][0]


def reply(provider, key, model, system, messages):
    """messages: [{'role': 'user'|'assistant', 'content': str}], the last one from the user. -> (text, usage dict or None)."""
    if provider == 'gemini': raise ValueError('Google Gemini is no longer offered for Direct API brains: add an OpenAI or Anthropic key instead.')
    if provider not in PROVIDERS: raise ValueError('Unknown AI provider.')
    if not messages or messages[-1]['role'] != 'user': raise ValueError('Nothing to answer.')
    return {'anthropic': _anthropic, 'openai': _openai}[provider](key, model or default_model(provider), system, _alternate(messages))


def _alternate(messages):
    """Providers want user/assistant turns in turn: join repeats, start with the user."""
    out = []
    for m in messages:
        text = str(m.get('content') or '').strip()
        if not text: continue
        if out and out[-1]['role'] == m['role']: out[-1]['content'] += '\n\n' + text
        else: out.append({'role': m['role'], 'content': text})
    while out and out[0]['role'] != 'user': out.pop(0)
    return out


def _anthropic(key, model, system, messages):
    import anthropic
    client = anthropic.Anthropic(api_key=key, timeout=TIMEOUT)
    try:
        # a policy decline is retried on Anthropic's fallback model in the same call (server-side fallbacks)
        r = client.beta.messages.create(model=model, max_tokens=MAX_TOKENS, system=system, messages=messages,
                                        output_config={'effort': 'medium'}, betas=['server-side-fallback-2026-07-01'], fallbacks='default')
    except anthropic.AuthenticationError: raise ValueError('Anthropic did not accept this API key.') from None
    except anthropic.PermissionDeniedError: raise ValueError('This Anthropic key may not use that model.') from None
    except anthropic.NotFoundError: raise ValueError(f'Anthropic has no model "{model}".') from None
    except anthropic.RateLimitError: raise ValueError('Anthropic is rate-limiting this key right now. Try again in a minute.') from None
    except anthropic.BadRequestError as e: raise ValueError(f'Anthropic refused the request: {e.message[:200]}') from None
    except anthropic.APIStatusError as e: raise ValueError(f'Anthropic error {e.status_code}. Try again shortly.') from None
    except anthropic.APIConnectionError: raise ValueError('Anthropic could not be reached from this server.') from None
    if r.stop_reason == 'refusal': raise ValueError('Claude declined to answer this message.')
    text = ''.join(b.text for b in r.content if b.type == 'text').strip()
    u = r.usage
    return text or '(no reply)', {'input_tokens': u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0),
                                  'output_tokens': u.output_tokens}


def _post(who, url, headers, body):
    rq = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**headers, 'content-type': 'application/json'})
    try:
        with urllib.request.urlopen(rq, timeout=TIMEOUT) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        try: msg = (json.load(e).get('error') or {}).get('message', '')
        except Exception: msg = ''
        if e.code in (401, 403): raise ValueError(f'{who} did not accept this API key.') from None
        if e.code == 429: raise ValueError(f'{who} is rate-limiting this key right now. Try again in a minute.') from None
        raise ValueError(f'{who} refused ({e.code}): {msg[:200]}' if msg else f'{who} error {e.code}') from None
    except Exception as e: raise ValueError(f'{who} could not be reached from this server ({type(e).__name__}).') from None


def _openai(key, model, system, messages):
    o = _post('OpenAI', 'https://api.openai.com/v1/chat/completions', {'authorization': 'Bearer ' + key},
              {'model': model, 'messages': [{'role': 'system', 'content': system}] + messages})
    m = ((o.get('choices') or [{}])[0] or {}).get('message') or {}
    if m.get('refusal'): raise ValueError('OpenAI declined to answer this message.')
    u = o.get('usage') or {}
    prompt = u.get('prompt_tokens') or 0; cached = min((u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0, prompt)
    return (m.get('content') or '').strip() or '(no reply)', {'input_tokens': prompt - cached, 'cache_read_input_tokens': cached,  # the in total stays the prompt
                                                               'output_tokens': u.get('completion_tokens')}

