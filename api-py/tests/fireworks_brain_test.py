"""Fireworks AI brain (staff_wiring.Fireworks): a Fireworks API key only, a model from the DeepSeek / Qwen / MiniMax / GLM list (the default when
none is picked), and sessions sent to the agent host as type 'fireworks' with the key. In-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/fireworks_brain_test.py"""
import asyncio, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import staff_wiring as SW, remote_agents as RAG


async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], enc_key=lambda t: 'enc:' + t, dec_key=lambda t: t[4:] if t.startswith('enc:') else '')
    fw = SW.BRAINS['fireworks']
    assert fw.label == 'Fireworks AI' and fw.DEFAULT in fw.MODELS and '' not in fw.MODELS
    groups = fw.model_groups()
    assert [g['family'] for g in groups] == ['DeepSeek', 'Qwen', 'MiniMax', 'GLM'] and all(len(g['models']) >= 2 for g in groups)
    # every model says what it is best at and its price per 1M tokens (input, output), shown in the pickers
    assert all(m['hint'] and 0 < m['price']['cached'] < m['price']['input'] <= m['price']['output'] for g in groups for m in g['models']), groups
    m4 = next(m for g in groups for m in g['models'] if m['id'].endswith('/minimax-m4'))
    assert m4['label'] == 'MiniMax M4' and m4['price'] == {'input': 0.80, 'cached': 0.05, 'output': 3.10}, m4
    # the agent host prices each turn with the same numbers (sitebuilder/service/fireworks_prices.py)
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location('fireworks_prices', pathlib.Path(__file__).resolve().parents[2] / 'sitebuilder/service/fireworks_prices.py')
    FPR = importlib.util.module_from_spec(spec); spec.loader.exec_module(FPR)
    assert FPR.PRICES == {m['id']: (m['price']['input'], m['price']['cached'], m['price']['output']) for g in groups for m in g['models']}, 'prices differ'
    # OpenAI: AI API brains price each reply here, the agent host prices Codex turns with an OpenAI key: the same table
    import direct_brain as DBR
    spec = importlib.util.spec_from_file_location('openai_prices', pathlib.Path(__file__).resolve().parents[2] / 'sitebuilder/service/openai_prices.py')
    OPR = importlib.util.module_from_spec(spec); spec.loader.exec_module(OPR)
    assert OPR.PRICES == DBR.OPENAI_PRICES, 'OpenAI prices differ'
    assert all(m in DBR.OPENAI_PRICES for m in DBR.PROVIDERS['openai']['models']), 'every offered OpenAI model has a price'
    # 100k fresh x $1 + 900k cached x $0.05 + 10k out x $5 (gpt-6.1-terra) = 0.1 + 0.045 + 0.05
    assert DBR.cost('openai', 'gpt-6.1-terra', {'input_tokens': 100000, 'cache_read_input_tokens': 900000, 'output_tokens': 10000}) == 0.195
    assert DBR.cost('anthropic', 'claude-opus-5-5', {'input_tokens': 5}) is None and DBR.cost('openai', 'not-a-model', {'input_tokens': 5}) is None
    assert {m['id'] for g in groups for m in g['models']} == fw.MODELS and all(m.startswith('accounts/fireworks/models/') for m in fw.MODELS)

    # no model picked: the default; a picked one is kept; the key is stored encrypted
    cfg = fw.configure(A, {'token': ' fw_abc '}, None, profile='brain_' + 'a' * 32)
    assert cfg == {'type': 'fireworks', 'model': fw.DEFAULT, 'auth': 'token', 'token_enc': 'enc:fw_abc', 'revision': cfg['revision']}, cfg
    q = 'accounts/fireworks/models/qwen4-max'
    assert fw.configure(A, {'token': 'fw_abc', 'model': q}, None)['model'] == q
    # a later check without the key keeps the saved one and the same revision
    again = fw.configure(A, {'auth': 'token', 'model': cfg['model'], 'token': ''}, cfg)
    assert again['token_enc'] == 'enc:fw_abc' and again['revision'] == cfg['revision']
    for bad in ({'token': 'fw_abc', 'auth': 'login'}, {'token': 'fw_abc', 'model': 'opus'}, {'token': 'fw_abc', 'model': 'accounts/fireworks/models/other'}, {}):
        try: fw.configure(A, bad, None); raise AssertionError(bad)
        except SW.WiringError as e: assert e.code == 400, (bad, e)

    # a pool brain's session: type fireworks, its key and model go to the agent host
    await A.db.staff_brains.insert_one({'id': 'brain_' + 'b' * 32, 'tenant_id': 't1', 'name': 'Qwen', **fw.configure(A, {'token': 'fw_xyz', 'model': q}, None)})
    out = await RAG.session_brain(A, 'brain_' + 'b' * 32, {})
    assert out['brain']['type'] == 'fireworks' and out['brain']['auth'] == 'token' and out['token'] == 'fw_xyz' and out['model'] == q, out
    assert await SW.brain_tools(A, 'fireworks', [], True) == []  # tools are allowed for it (Claude Code underneath)
    # who may give a brain a key: the admin always; anyone for an AI API brain; Fireworks AI for everyone only with PV_FIREWORKS_ALL
    os.environ.pop('PV_FIREWORKS_ALL', None)
    assert SW.key_brain_ok('fireworks', True) and SW.key_brain_ok('api', False)
    assert not SW.key_brain_ok('fireworks', False) and not SW.key_brain_ok('claude_code', False) and not SW.key_brain_ok('codex', False)
    os.environ['PV_FIREWORKS_ALL'] = '1'
    assert SW.key_brain_ok('fireworks', False) and not SW.key_brain_ok('claude_code', False) and not SW.key_brain_ok('codex', False)
    os.environ.pop('PV_FIREWORKS_ALL')
    print('fireworks_brain_test ok')


asyncio.run(main())
