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
# with an agent host it runs like the other brains: Claude Code on an Anthropic key, Codex on an OpenAI key (same tools, MCP, automations)
import remote_agents as RAG
assert RAG.api_engine({'provider': 'anthropic'}) == 'claude_code' and RAG.api_engine({'provider': 'openai'}) == 'codex'
assert RAG.api_model({'provider': 'anthropic', 'model': 'claude-opus-5-5'}) == 'opus' and RAG.api_model({'provider': 'anthropic', 'model': 'claude-haiku-5-5'}) == 'haiku'
assert RAG.api_model({'provider': 'openai', 'model': 'gpt-6.1-terra'}) == 'gpt-6.1-terra'
class DB_:  # an in-memory staff_brains with one Direct API brain of each provider
    def __init__(self, docs): self.docs = docs
    async def find_one(self, q): return next((d for d in self.docs if d['id'] == q['id']), None)
ida, ido = 'brain_' + 'a' * 32, 'brain_' + 'b' * 32
A2 = types.SimpleNamespace(dec_key=A.dec_key, db=types.SimpleNamespace(staff_brains=DB_([
    {'id': ida, 'type': 'api', 'provider': 'anthropic', 'model': 'claude-sonnet-5-5', 'auth': 'token', 'token_enc': A.enc_key('sk-ant-key'), 'name': 'Claude key'},
    {'id': ido, 'type': 'api', 'provider': 'openai', 'model': 'gpt-6.1-terra', 'auth': 'token', 'token_enc': A.enc_key('sk-openai'), 'name': 'OpenAI key'}])))
sa, so = asyncio.run(RAG.session_brain(A2, ida, {})), asyncio.run(RAG.session_brain(A2, ido, {}))
assert 'type' not in sa['brain'] and sa['token'] == 'sk-ant-key' and sa['model'] == 'sonnet', sa  # Claude Code
assert so['brain']['type'] == 'codex' and so['token'] == 'sk-openai' and so['model'] == 'gpt-6.1-terra', so
# the turn goes to that engine's session flow when an agent host is configured; without one it stays a direct chat (above)
ran = []
async def eng_run(self, A_, ctx_): ran.append(self.type); return 'from ' + self.type
old_cc, old_cx, old_cfg = SW.ClaudeCode.run, SW.Codex.run, RAG.config
SW.ClaudeCode.run = SW.Codex.run = eng_run; RAG.config = lambda A_, f='remote-agents.json': {'url': 'x', 'token': 't'}
try:
    for prov, want in (('anthropic', 'claude_code'), ('openai', 'codex')):
        c = {**ctx, 'wire': {'brain': {**ctx['wire']['brain'], 'id': ida, 'provider': prov}}}
        assert asyncio.run(br.run(A, c)) == 'from ' + want
    assert ran == ['claude_code', 'codex']
    c = {**ctx, 'verification': True, 'wire': {'brain': {**ctx['wire']['brain'], 'id': ida}}}  # Add and check: a quick direct call
    DB.reply = fake; assert asyncio.run(br.run(A, c)) == 'Hi Ada'
finally: SW.ClaudeCode.run, SW.Codex.run, RAG.config = old_cc, old_cx, old_cfg
print('direct_brain_test ok')
