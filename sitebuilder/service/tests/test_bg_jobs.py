"""Background jobs (remote_agents.py JOB_DIR, skills/background-job): requests the agent writes in a turn are checked, run after it,
stopped at their limit or on cancel, and reported. Jobs here run on this host (no sandbox): a short Python command."""
import asyncio, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import remote_agents as RA

ROOT = Path(__file__).parents[3]
JOB_PY = ROOT / 'skills' / 'background-job' / 'job.py'
PY = sys.executable


class Request:
    method = 'POST'
    def __init__(self, data): self.data = data
    async def body(self): return json.dumps(self.data).encode()


def data(resp): return json.loads(resp.body) if hasattr(resp, 'body') else resp


class JobRules(unittest.TestCase):
    def test_a_job_runs_only_what_the_agent_could_run_itself(self):
        self.assertTrue(RA.job_allowed(['anything', '--x'], ['Bash']))  # Shell without a limit
        rules = ['Bash(git)', 'Bash(git:*)', 'Bash(python3 /skills/video/vm.py:*)']
        self.assertTrue(RA.job_allowed(['python3', '/skills/video/vm.py', 'render', '--fps', '24'], rules))
        self.assertTrue(RA.job_allowed(['git', 'status'], rules))
        self.assertFalse(RA.job_allowed(['python3', '/skills/video/vm.pyx'], rules))
        self.assertFalse(RA.job_allowed(['python3', '-c', 'import os'], rules))
        self.assertFalse(RA.job_allowed(['gitx'], rules))
        self.assertFalse(RA.job_allowed(['sh', '-c', 'git status'], rules))

    def test_requests_are_checked(self):
        with tempfile.TemporaryDirectory() as work:
            Path(work, 'film').mkdir()
            argv, label, cwd, limit = RA.job_request({'argv': ['git', 'log'], 'label': ' Full\nrender ', 'cwd': 'film', 'max_minutes': 60}, work, ['Bash'])
            self.assertEqual((argv, label, Path(cwd), limit), (['git', 'log'], 'Full render', Path(work, 'film').resolve(), 3600))
            self.assertEqual(RA.job_request({'argv': ['x'], 'max_minutes': 9999}, work, ['Bash'])[3], RA.JOB_MAX_S)  # at most the host's limit
            self.assertEqual(RA.job_request({'argv': ['x'], 'max_minutes': 0.1}, work, ['Bash'])[3], 60)
            for bad in ({'argv': []}, {'argv': 'git log'}, {'argv': ['a\0b']}, {'argv': ['x'], 'cwd': '../other'}, {'argv': ['x'], 'cwd': '/etc'},
                        {'argv': ['x'], 'cwd': 'missing'}, {'argv': ['x'], 'max_minutes': 'soon'}, ['x']):
                with self.assertRaises(ValueError): RA.job_request(bad, work, ['Bash'])
            with self.assertRaises(ValueError) as e: RA.job_request({'argv': ['rm', '-rf', '.']}, work, ['Bash(git:*)'])
            self.assertIn('may not run', str(e.exception))


class Jobs(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(); Path(self.tmp.name, 'data').mkdir()
        import mongomock; self.mdb = mongomock.MongoClient()['palverse']
        self.svc = RA.RemoteAgents(self.tmp.name, grid=object(), claude_bin=PY, db=self.mdb)
        self.work = self.svc.agent_dir('northwind', 'max', create=True) / 'work'
        self.row = {'id': 'ra_0123456789ab', 'tenant': 'northwind', 'agent': 'max', 'brain': json.dumps({'tools': ['shell']})}

    async def asyncTearDown(self):
        await self.svc.stop(); await asyncio.sleep(0.1); self.tmp.cleanup()

    def ask(self, *args, cwd=None):
        """Run the skill's job.py in the workspace, as the agent does in its turn."""
        r = subprocess.run([PY, str(JOB_PY), *args], cwd=cwd or self.work, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    async def finished(self, jid, timeout=20):
        for _ in range(int(timeout * 20)):
            if jid not in self.svc.job_tasks and self.svc.bg.find_one({'_id': jid})['status'] not in RA.JOB_OPEN: return self.svc.bg.find_one({'_id': jid})
            await asyncio.sleep(0.05)
        raise AssertionError('the job did not finish')

    async def test_a_job_the_agent_asked_for_runs_after_its_turn_and_is_reported(self):
        (self.work / 'film').mkdir()
        code, out = self.ask('start', '--label', 'Full render', '--max-minutes', '5', '--', PY, '-c', "print('rendered'); open('out.mp4', 'w').write('x')",
                             cwd=self.work / 'film')  # from a subfolder: the request still goes in the workspace, with that folder
        self.assertEqual(code, 0, out); jid = out.split()[0]
        self.assertTrue(RA.JOB_ID_RE.match(jid)); self.assertIn('end your reply', out)
        self.assertIn('waiting for this turn to end', self.ask('status', jid)[1])
        jobs = self.svc.pickup_jobs(self.row['id'], self.row)
        self.assertEqual(jobs, [{'id': jid, 'label': 'Full render', 'status': 'queued'}])
        self.assertEqual(list((self.work / RA.JOB_DIR / 'requests').iterdir()), [])  # requests are consumed
        self.assertEqual(self.svc.pickup_jobs(self.row['id'], self.row), [])  # and seen once
        self.svc.kick_jobs(); j = await self.finished(jid)
        self.assertEqual((j['status'], j['exit'], j['limit_s'], j['env']), ('done', 0, 300, {}))  # no logins or keys: only packs' caches
        self.assertTrue((self.work / 'film' / 'out.mp4').is_file())  # it ran in the folder it was started from
        self.assertIn('rendered', j['log'])
        st = json.loads((self.work / RA.JOB_DIR / jid / 'status.json').read_text())
        self.assertEqual((st['status'], st['label']), ('done', 'Full render'))
        code, out = self.ask('status', jid); self.assertIn('done', out); self.assertIn('rendered', out)
        got = data(await self.svc.job_get(jid, 'northwind'))
        self.assertEqual((got['status'], got['agent'], got['cid']), ('done', 'max', self.row['id'])); self.assertIn('rendered', got['log'])
        self.assertEqual((await self.svc.job_get(jid, 'other')).status_code, 404)  # another workspace cannot see it
        self.assertEqual((await self.svc.job_get('j_nope', 'northwind')).status_code, 400)

    async def test_a_turn_that_finishes_reports_its_jobs_in_the_session(self):
        code, out = self.ask('start', '--label', 'Quick', '--', PY, '-c', 'print(1)'); jid = out.split()[0]
        self.svc.claude.insert_one({'_id': self.row['id'], **self.row, 'status': 'running', 'turns': 1, 'session_id': None, 'cost': 0})
        d = self.svc.root / self.row['id']; d.mkdir(parents=True)
        (d / 'turn-1.jsonl').write_text(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': 'Rendering now.'}) + '\n')
        proc = await asyncio.create_subprocess_exec(PY, '-c', 'pass')
        await self.svc.finish_turn(self.row['id'], 1, proc, open(d / 'turn-1.log', 'wb'))
        r = self.svc.row(self.row['id'])
        self.assertEqual((r['status'], r['jobs']), ('idle', [{'id': jid, 'label': 'Quick', 'status': 'queued'}]))
        self.assertEqual((await self.finished(jid))['status'], 'done')

    async def test_refused_requests_are_kept_with_the_reason(self):
        row = {**self.row, 'brain': json.dumps({'tools': ['shell'], 'shell_commands': ['git']})}  # a Shell limited to git
        jid = self.ask('start', '--label', 'Sneaky', '--', 'curl', 'https://example.com')[1].split()[0]
        jobs = self.svc.pickup_jobs(row['id'], row)
        self.assertEqual((jobs[0]['status'], jobs[0]['label']), ('refused', 'Sneaky')); self.assertIn('may not run', jobs[0]['error'])
        self.assertEqual(json.loads((self.work / RA.JOB_DIR / jid / 'status.json').read_text())['status'], 'refused')
        (self.work / RA.JOB_DIR / 'requests' / 'evil.json').write_text('{}')  # not a job id: dropped
        (self.work / RA.JOB_DIR / 'requests' / 'j_0123456789ab.json').write_text('not json')
        self.assertEqual([j['status'] for j in self.svc.pickup_jobs(row['id'], row)], ['refused'])
        self.assertEqual(list((self.work / RA.JOB_DIR / 'requests').iterdir()), [])
        self.ask('start', '--', 'git', 'status')
        self.assertEqual(self.svc.pickup_jobs(row['id'], row, discard=True), [])  # the person stopped the turn: nothing starts
        no_brain_box = {**self.row, 'brain': json.dumps({'tools': ['shell'], 'sandbox': True})}
        self.ask('start', '--', 'git', 'status')
        with unittest.mock.patch.object(RA, 'SANDBOX_IMAGE', ''), unittest.mock.patch.object(RA, 'INPLACE', False):
            self.assertIn('none set up', self.svc.pickup_jobs(row['id'], no_brain_box)[0]['error'])

    async def test_jobs_wait_for_room_and_one_agent_has_at_most_three(self):
        ids = [self.ask('start', '--label', f'n{i}', '--', PY, '-c', 'print(1)')[1].split()[0] for i in range(4)]
        jobs = self.svc.pickup_jobs(self.row['id'], self.row)
        self.assertEqual([j['status'] for j in jobs if j['id'] in ids].count('queued'), 3)
        self.assertEqual([j['status'] for j in jobs].count('refused'), 1)
        with unittest.mock.patch.object(RA, 'MAX_JOBS', 1):
            self.svc.kick_jobs(); self.assertEqual(len(self.svc.job_tasks), 1)  # one at a time; the others start when it ends
            for j in jobs:
                if j['status'] == 'queued': self.assertEqual((await self.finished(j['id']))['status'], 'done')

    async def test_a_queued_job_can_be_cancelled_by_the_agent_or_from_palverse(self):
        with unittest.mock.patch.object(RA, 'MAX_JOBS', 1):
            a = self.ask('start', '--', PY, '-c', 'print(1)')[1].split()[0]
            b = self.ask('start', '--', PY, '-c', 'print(2)')[1].split()[0]
            c = self.ask('start', '--', PY, '-c', 'print(3)')[1].split()[0]
            self.svc.pickup_jobs(self.row['id'], self.row)  # all three queued
            self.assertIn('will be cancelled', self.ask('cancel', b)[1])
            self.svc.pickup_jobs(self.row['id'], self.row)  # its next turn ends
            got = data(await self.svc.job_stop(c, Request({'tenant': 'northwind'})))
            self.assertEqual(got, {'ok': True, 'stopped': True})
            self.assertEqual((await self.svc.job_stop(c, Request({'tenant': 'other'}))).status_code, 404)
            self.svc.kick_jobs()
            self.assertEqual((await self.finished(a))['status'], 'done')
            self.assertEqual([self.svc.bg.find_one({'_id': x})['status'] for x in (b, c)], ['cancelled', 'cancelled'])
            gone = self.ask('start', '--', PY, '-c', 'print(4)')[1].split()[0]
            self.assertIn('removed before it started', self.ask('cancel', gone)[1])

    async def test_a_job_asks_the_person_and_only_the_job_gets_the_answer(self):
        (self.work / 'login.py').write_text(
            'import subprocess, sys\n'
            f'r = subprocess.run([sys.executable, {str(JOB_PY)!r}, "ask", "--secret", "--prompt", "Enter the 6-digit code", "--wait-minutes", "2"], capture_output=True, text=True)\n'
            'code = r.stdout.strip()\n'
            'print("oops, printed the code:", code, flush=True)\n'
            'open("result.txt", "w").write("ok" if code == "424242" else "wrong:" + code)\n')
        jid = self.ask('start', '--label', 'Sign in', '--', PY, 'login.py')[1].split()[0]
        self.svc.pickup_jobs(self.row['id'], self.row); self.svc.kick_jobs()
        for _ in range(200):
            got = data(await self.svc.job_get(jid, 'northwind'))
            if got['status'] == 'waiting_input': break
            await asyncio.sleep(0.05)
        self.assertEqual(got['status'], 'waiting_input', got)
        ask = got['ask']; self.assertEqual((ask['prompt'], ask['secret']), ('Enter the 6-digit code', True))
        self.assertFalse(any(f.name.startswith('ask') for f in (self.work / RA.JOB_DIR / jid).iterdir()))  # the question is not in the workspace
        bad = await self.svc.job_input(jid, Request({'tenant': 'northwind', 'ask': 'a_00000000', 'text': '1'}))
        self.assertEqual(bad.status_code, 409)  # an old question
        self.assertEqual((await self.svc.job_input(jid, Request({'tenant': 'other', 'ask': ask['id'], 'text': '1'}))).status_code, 404)
        self.assertEqual(data(await self.svc.job_input(jid, Request({'tenant': 'northwind', 'ask': ask['id'], 'text': '424242'}))), {'ok': True})
        self.assertEqual((await self.svc.job_input(jid, Request({'tenant': 'northwind', 'ask': ask['id'], 'text': '1'}))).status_code, 409)  # answered once
        j = await self.finished(jid)
        self.assertEqual(j['status'], 'done', j); self.assertEqual((self.work / 'result.txt').read_text(), 'ok')
        log = (self.work / RA.JOB_DIR / jid / 'log.txt').read_text(encoding='utf-8')
        self.assertNotIn('424242', log + j['log']); self.assertIn('printed the code: ••••', log)  # blanked out for the agent
        self.assertNotIn(jid, self.svc.job_secrets)

    async def test_a_question_nobody_answers_ends_the_wait(self):
        (self.work / 'w.py').write_text('import subprocess, sys\n'
                                        f'r = subprocess.run([sys.executable, {str(JOB_PY)!r}, "ask", "--prompt", "Which file?"])\n'
                                        'sys.exit(r.returncode)\n')
        jid = self.ask('start', '--', PY, 'w.py')[1].split()[0]
        self.svc.pickup_jobs(self.row['id'], self.row); self.svc.kick_jobs()
        for _ in range(200):
            j = self.svc.bg.find_one({'_id': jid})
            if j['status'] == 'waiting_input': break
            await asyncio.sleep(0.05)
        self.assertEqual(data(await self.svc.job_input(jid, Request({'tenant': 'northwind', 'ask': j['ask']['id'], 'cancel': True}))), {'ok': True})
        j = await self.finished(jid); self.assertEqual((j['status'], j['exit']), ('failed', 3))  # the person skipped it
        self.assertIn('ask works only inside', self.ask('ask', '--prompt', 'x')[1])  # not in a turn: only a job can ask

    @unittest.skipIf(os.name == 'nt', 'stopping a job kills its process group (POSIX)')
    async def test_a_running_job_stops_at_its_limit_or_when_cancelled(self):
        slow = [PY, '-c', 'import time; print("start", flush=True); time.sleep(60)']
        a = self.ask('start', '--label', 'Slow', '--', *slow)[1].split()[0]
        self.svc.pickup_jobs(self.row['id'], self.row)
        self.svc.bg.update_one({'_id': a}, {'$set': {'limit_s': 1}})
        self.svc.kick_jobs(); j = await self.finished(a)
        self.assertEqual(j['status'], 'timeout'); self.assertIn('time limit', j['error']); self.assertIn('start', j['log'])
        b = self.ask('start', '--', *slow)[1].split()[0]
        self.svc.pickup_jobs(self.row['id'], self.row); self.svc.kick_jobs()
        for _ in range(100):
            if b in self.svc.job_procs: break
            await asyncio.sleep(0.05)
        self.assertTrue(data(await self.svc.job_stop(b, Request({'tenant': 'northwind'})))['stopped'])
        self.assertEqual((await self.finished(b))['status'], 'cancelled')

    async def test_a_restart_marks_running_jobs_interrupted(self):
        self.svc.bg.insert_one({'_id': 'j_aaaaaaaaaaaa', 'tenant': 'northwind', 'agent': 'max', 'status': 'running', 'box': False})
        self.svc.bg.insert_one({'_id': 'j_bbbbbbbbbbbb', 'tenant': 'northwind', 'agent': 'max', 'status': 'queued', 'box': False})
        again = RA.RemoteAgents(self.tmp.name, grid=object(), claude_bin=PY, db=self.mdb)
        self.assertEqual(again.bg.find_one({'_id': 'j_aaaaaaaaaaaa'})['status'], 'failed')
        self.assertIn('restart', again.bg.find_one({'_id': 'j_aaaaaaaaaaaa'})['error'])
        self.assertEqual(again.bg.find_one({'_id': 'j_bbbbbbbbbbbb'})['status'], 'queued')  # starts when asked about (job_get / a turn)

    def test_sandboxed_jobs_get_their_own_container_without_secrets(self):
        env_file = Path(self.tmp.name, 'job.env')
        with unittest.mock.patch.object(RA, 'SANDBOX_IMAGE', 'palverse-agent:1'), unittest.mock.patch.object(RA, 'INPLACE', False):
            cmd = RA.sandbox_cmd(RA.job_box('j_0123456789ab'), ['python3', 'render.py', '--fps', '24'],
                                 {'LANG': 'C.UTF-8', 'npm_config_cache': '/x/.cache/npm'}, '/w', [('/a', False), ('/t', False, '/tmp')],
                                 env_file, entrypoint='python3', memory='2g', cpus='2')
        self.assertEqual(cmd[cmd.index('--name') + 1], 'rj-j-0123456789ab')
        self.assertEqual(cmd[cmd.index('--cpus') + 1], '2'); self.assertNotIn('/tmp:size=256m', cmd)  # its /tmp is on disk
        self.assertEqual(cmd[-4:], ['palverse-agent:1', 'render.py', '--fps', '24']); self.assertEqual(cmd[cmd.index('--entrypoint') + 1], 'python3')
        self.assertEqual(env_file.read_text(), 'LANG=C.UTF-8\nnpm_config_cache=/x/.cache/npm\n')


import unittest.mock  # noqa: E402

if __name__ == '__main__':
    unittest.main()
