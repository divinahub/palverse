"""Direct API brains (direct_brain.py + staff_wiring.DirectBrain): settings, a chat turn from the log, provider errors. No network:
the provider call is replaced. Run: PV_SRV=api-py python api-py/tests/direct_brain_test.py"""
import asyncio, base64, os, sys, types
sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
import direct_brain as DB
import staff_wiring as SW

# providers want alternating turns that start with the user
assert DB._alternate([{'role': 'assistant', 'content': 'hi'}, {'role': 'user', 'content': 'a'}, {'role': 'user', 'content': 'b'}, {'role': 'assistant', 'content': ''}]) \
    == [{'role': 'user', 'content': 'a\n\nb'}]
try: DB.reply('nope', 'k', '', 's', [{'role': 'user', 'content': 'x'}]); raise AssertionError
except ValueError: pass

A = types.SimpleNamespace(enc_key=lambda s: 'enc:' + base64.b64encode(s.encode()).decode(), dec_key=lambda s: base64.b64decode(s[4:]).decode() if s else '')
br = SW.BRAINS['api']
# settings: a provider and its key (kept encrypted); the default model; the key stays when only the model changes
try: br.configure(A, {'provider': 'nope', 'token': 'k'}, None); raise AssertionError
except SW.WiringError as e: assert e.code == 400
try: br.configure(A, {'provider': 'anthropic'}, None); raise AssertionError
except SW.WiringError as e: assert 'API key' in str(e)
cfg = br.configure(A, {'provider': 'anthropic', 'token': 'sk-ant-abc'}, None)
assert cfg['model'] == 'claude-opus-5-5' and cfg['token_enc'].startswith('enc:') and 'sk-ant-abc' not in str(cfg) and cfg['auth'] == 'token'
again = br.configure(A, {'model': 'claude-sonnet-5-5'}, cfg | {'revision': cfg['revision']})
assert again['token_enc'] == cfg['token_enc'] and again['model'] == 'claude-sonnet-5-5' and again['revision'] != cfg['revision']
assert br.public(cfg) == {'type': 'api', 'provider': 'anthropic', 'model': 'claude-opus-5-5', 'auth': 'token'}

# a turn: the chat log goes along, the key is decrypted only for the call, the reply and usage come back
seen = {}
def fake(provider, key, model, system, messages):
    seen.update(provider=provider, key=key, model=model, system=system, messages=messages)
    return 'Hi Ada', {'input_tokens': 10, 'output_tokens': 3}
DB.reply = fake
ctx = {'wire': {'brain': cfg}, 'staff_name': 'Alex', 'text': 'What can you do?', 'state': {},
       'recent': [{'r': 'user', 't': 'hello'}, {'r': 'assistant', 't': 'Hi!'}]}
assert asyncio.run(br.run(A, ctx)) == 'Hi Ada' and ctx['usage'] == {'input_tokens': 10, 'output_tokens': 3}
assert seen['key'] == 'sk-ant-abc' and seen['model'] == 'claude-opus-5-5' and 'You are Alex' in seen['system'] and 'no tools' in seen['system']
assert [m['role'] for m in seen['messages']] == ['user', 'assistant', 'user'] and seen['messages'][-1]['content'] == 'What can you do?'

# a provider error reaches the chat as a plain message
def bad(*a): raise ValueError('Anthropic did not accept this API key.')
DB.reply = bad
try: asyncio.run(br.run(A, ctx)); raise AssertionError
except SW.WiringError as e: assert e.code == 502 and 'did not accept' in str(e)
print('direct_brain_test ok')
