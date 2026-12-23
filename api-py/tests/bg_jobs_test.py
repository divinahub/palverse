"""Background jobs in chats (staff_wiring.py watch_jobs, check_jobs, job_ended, /jobs, /stop): a job a turn started is watched on
the agent host, and when it ends the agent's next turn in that chat hears how it went. Fake agent host; nothing leaves this process.
Run: .venv/bin/python api-py/tests/bg_jobs_test.py"""
import asyncio, os, sys, types
from pathlib import Path
sys.path.insert(0, os.environ.get('PV_SRV', str(Path(__file__).parents[1])))
import staff_wiring as SW
import remote_agents as RAG
from mongomock_motor import AsyncMongoMockClient

JOB, JOB2 = 'j_0123456789ab', 'j_ba9876543210'


async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'])
    host = {JOB: {'status': 'running'}, JOB2: {'status': 'queued'}}
    calls = []
    async def remote(A_, method, path, body=None, timeout=60):
        calls.append((method, path, body))
        jid = path.split('/')[2].split('?')[0]
        if jid not in host: return 404, {'error': 'Job not found.'}
        if method == 'POST': host[jid] = {'status': 'cancelled'}; return 200, {'ok': True, 'stopped': True}
        return 200, {'id': jid, **host[jid]}
    RAG.remote = remote
    resumed, said = [], []
    async def resume_turn(A_, wid, chat_id, label, text, role=None, via=None):
        resumed.append((wid, chat_id, label, text)); return ({}, None)
    SW.resume_turn = resume_turn

    # a turn's end lists the jobs it started: one row each, however often the session is read
    ctx = {'wire': {'id': 'w1'}, 'chat_id': 555, 'tenant': 'acme'}
    jobs = [{'id': JOB, 'label': 'Full render, 24 fps', 'status': 'queued'}, {'id': 'evil', 'label': 'x'}, 'nope']
    await SW.watch_jobs(A, ctx, jobs); await SW.watch_jobs(A, ctx, jobs)
    await SW.watch_jobs(A, {'wire': {}, 'chat_id': None, 'tenant': 'acme'}, [{'id': JOB2}])  # a test run has no chat: not watched
    rows = await SW.BG(A).find().to_list(10)
    assert [(r['job_id'], r['chat_id'], r['status'], r['label']) for r in rows] == [(JOB, '555', 'open', 'Full render, 24 fps')], rows

    # still running: nothing happens
    assert await SW.check_jobs(A) == [] and not resumed
    assert calls[-1] == ('GET', f'/jobs/{JOB}?tenant=acme', None)
    assert '⏳ Full render, 24 fps' in await SW.chat_jobs_text(A, 'w1', '555')
    assert 'No background jobs' in await SW.chat_jobs_text(A, 'w1', '999')

    # it ended: the chat's next turn hears how, with the end of its log, once
    host[JOB] = {'status': 'done', 'exit': 0, 'started': 1000.0, 'ended': 1000.0 + 43 * 60, 'log': 'frame 1080/1080\nwrote film.mp4\n'}
    await asyncio.gather(*await SW.check_jobs(A))
    assert len(resumed) == 1, resumed
    wid, chat, label, text = resumed[0]
    assert (wid, chat, label) == ('w1', '555', '[background job] Full render, 24 fps')
    assert text.startswith(f'[Palverse: your background job {JOB} "Full render, 24 fps" finished after 43 min]'), text
    assert 'wrote film.mp4' in text and '[[send: path]]' in text and 'not a new message from the person' in text
    assert await SW.check_jobs(A) == [] and len(resumed) == 1  # reported once
    assert '✅ Full render, 24 fps · done' in await SW.chat_jobs_text(A, 'w1', '555')

    # a failure says why; a job the host lost counts as failed
    note = SW.job_note({'job_id': JOB2, 'label': 'Export'}, {'status': 'timeout', 'error': 'Stopped after 60 minutes (its time limit).'})
    assert 'was stopped at its time limit. Stopped after 60 minutes' in note and '--max-minutes' in note
    assert 'exit code 3' in SW.job_note({'job_id': JOB2}, {'status': 'failed', 'exit': 3})
    await SW.watch_jobs(A, ctx, [{'id': 'j_aaaaaaaaaaaa', 'label': 'Lost'}])
    await asyncio.gather(*await SW.check_jobs(A))
    assert 'no longer has this job' in resumed[-1][3]

    # /stop cancels the chat's open jobs; a cancelled job does not start a turn
    await SW.watch_jobs(A, ctx, [{'id': JOB2, 'label': 'Second'}])
    assert await SW.stop_chat_jobs(A, 'w1', '555') == 1 and calls[-1] == ('POST', f'/jobs/{JOB2}/stop', {'tenant': 'acme'})
    n = len(resumed); await asyncio.gather(*await SW.check_jobs(A))
    assert len(resumed) == n and (await SW.BG(A).find_one({'job_id': JOB2}))['status'] == 'cancelled'

    # the chat stayed busy (resume_turn gave up): at least it is told the job ended
    async def busy(*a, **k): return None
    SW.resume_turn = busy
    class Ch:
        async def send(self, A_, w, chat_id, text): said.append((chat_id, text))
    await A.db.staff_wiring.insert_one({'id': 'w1', 'channel': {'type': 'telegram_bot'}})
    real = SW.CHANNELS.get('telegram_bot'); SW.CHANNELS['telegram_bot'] = Ch()
    try: await SW.job_ended(A, {'job_id': JOB, 'wid': 'w1', 'chat_id': '555', 'label': 'Full render'}, {'status': 'done'})
    finally: SW.CHANNELS['telegram_bot'] = real
    assert said == [('555', '✅ Background job "Full render" finished. Ask me for the result.')], said

    # a job asks for an OTP: the chat gets the question once; the next message goes to the job, is deleted, and never reaches the agent
    A2 = types.SimpleNamespace(db=AsyncMongoMockClient()['t2'], dec_key=lambda s: 'tok')
    await A2.db.staff_wiring.insert_one({'id': 'w1', 'channel': {'type': 'telegram_bot', 'token_enc': 'x'}})
    said.clear(); deleted, inputs = [], []
    class Tg(Ch):
        type = 'telegram_bot'
        def token(self, A_, w): return 'tok'
    tg = Tg(); SW.CHANNELS['telegram_bot'] = tg
    SW.tg_call = lambda tok, method, params=None, **k: deleted.append((method, params))
    import time
    ask = {'id': 'a_0000beef', 'prompt': 'Enter the 6-digit code', 'secret': True, 'expires': time.time() + 600}
    host.clear(); host[JOB] = {'status': 'waiting_input', 'ask': ask}; host[JOB2] = {'status': 'waiting_input', 'ask': {**ask, 'id': 'a_0000cafe', 'secret': False, 'prompt': 'Which file?'}}
    async def remote2(A_, method, path, body=None, timeout=60):
        jid = path.split('/')[2].split('?')[0]
        if path.endswith('/input'):
            inputs.append((jid, body))
            if host[jid].get('ask', {}).get('id') != body['ask']: return 409, {'error': 'The job is not waiting for this answer any more.'}
            host[jid] = {'status': 'running'}; return 200, {'ok': True}
        return 200, {'id': jid, **host[jid]}
    RAG.remote = remote2
    ctx2 = {'wire': {'id': 'w1'}, 'chat_id': '555', 'tenant': 'acme'}
    await SW.watch_jobs(A2, ctx2, [{'id': JOB, 'label': 'Sign in'}]); await SW.watch_jobs(A2, ctx2, [{'id': JOB2, 'label': 'Pick'}])
    await SW.check_jobs(A2); await SW.check_jobs(A2)
    assert len(said) == 1 and said[0][1].startswith('🔐 The background job "Sign in" needs your input:\nEnter the 6-digit code'), said  # once; Pick waits its turn
    assert 'goes to the job only' in said[0][1] and 'deleted from this chat' in said[0][1] and '/cancel' in said[0][1]
    row = await SW.waiting_job(A2, 'w1', '555'); assert row['job_id'] == JOB
    msg = SW.Inbound('555', ' 424242 ', {'id': 1}, message_id=77)
    line = await SW.job_answer(A2, {'id': 'w1'}, tg, msg, row)
    assert line == '✅ Passed to "Sign in". Your message was removed from this chat.', line
    assert inputs[-1] == (JOB, {'tenant': 'acme', 'ask': 'a_0000beef', 'text': '424242'})
    assert deleted == [('deleteMessage', {'chat_id': '555', 'message_id': 77})]
    await SW.check_jobs(A2)  # Sign in answered and running: now the other job's question is asked
    assert said[-1][1].startswith('❓ The background job "Pick" needs your input:\nWhich file?') and 'deleted' not in said[-1][1], said
    row = await SW.waiting_job(A2, 'w1', '555'); assert row['job_id'] == JOB2
    assert await SW.job_answer(A2, {'id': 'w1'}, tg, SW.Inbound('555', '/cancel', {}), row, cancel=True) == '⏭ Skipped. "Pick" carries on without it.'
    assert inputs[-1][1] == {'tenant': 'acme', 'ask': 'a_0000cafe', 'cancel': True} and len(deleted) == 1  # not secret: not deleted
    assert await SW.waiting_job(A2, 'w1', '555') is None  # the chat's messages go to the agent again
    # a question that went away unanswered (the job stopped waiting) is reported as expired
    host[JOB] = {'status': 'waiting_input', 'ask': {**ask, 'id': 'a_00000001'}}; await SW.check_jobs(A2)
    host[JOB] = {'status': 'running'}; await SW.check_jobs(A2)
    assert said[-1][1] == '⌛ The question from "Sign in" expired.', said[-1]
    # an answer to a question the job no longer has: not passed on, and a secret is not suggested for the agent
    host[JOB] = {'status': 'waiting_input', 'ask': {**ask, 'id': 'a_00000002'}}; await SW.check_jobs(A2)
    row = await SW.waiting_job(A2, 'w1', '555'); host[JOB] = {'status': 'running'}
    assert await SW.job_answer(A2, {'id': 'w1'}, tg, SW.Inbound('555', '1', {}), row) == '⌛ "Sign in" is no longer waiting for that answer.'
    print('bg jobs ok')


asyncio.run(main())
