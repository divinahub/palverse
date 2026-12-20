"""Agent sandbox (customer workspaces): the docker command, what the brain spec carries, which skills a sandboxed session keeps."""
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import remote_agents as RA, skills as S


def make(root, sid, conf):
    d = Path(root) / sid; d.mkdir(parents=True)
    (d / 'SKILL.md').write_text(f'---\nname: {sid}\ndescription: test skill {sid}\n---\n')
    (d / 'palverse.json').write_text(json.dumps({'label': sid, 'summary': sid, 'risk': 'low', 'help': '', **conf}))
    return d


class SandboxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
    def tearDown(self): self.tmp.cleanup()

    def test_command_is_locked_down_and_keeps_secrets_off_the_command_line(self):
        env_file = Path(self.root) / 'turn-1.env'
        RA.SANDBOX_IMAGE = 'palverse-agent'
        cmd = RA.sandbox_cmd('ra-x-1', ['/root/.local/bin/claude', '-p', 'hi', '--tools', 'Bash'],
                             {'CLAUDE_CODE_OAUTH_TOKEN': 'sk-secret', 'PALVERSE_TOKEN_MAIL': 'pvs_1', 'PATH': '/evil', 'HOME': '/root', 'X': 'y\nZ=1'},
                             '/data/agents/acme/alex/work', [('/data/agents/acme/alex', False), ('/opt/skills', True)], env_file)
        line = ' '.join(cmd)
        for flag in ('--runtime=runsc', '--read-only', '--cap-drop ALL', 'no-new-privileges', '--user 10001:10001', '--network palverse-agents',
                     '--pids-limit', '--memory', '-w /data/agents/acme/alex/work', '-v /data/agents/acme/alex:/data/agents/acme/alex',
                     '-v /opt/skills:/opt/skills:ro', '/etc/resolv.conf:ro'):
            self.assertIn(flag, line)
        self.assertNotIn('sk-secret', line)  # secrets only in the env file
        self.assertEqual(cmd[cmd.index('palverse-agent') + 1:], ['-p', 'hi', '--tools', 'Bash'])  # the host's claude path is dropped
        self.assertNotIn('docker.sock', line)
        self.assertEqual(env_file.read_text().split(), ['CLAUDE_CODE_OAUTH_TOKEN=sk-secret', 'PALVERSE_TOKEN_MAIL=pvs_1'])  # no PATH/HOME, no multi-line values
        self.assertEqual(env_file.stat().st_mode & 0o777, 0o600)

    def test_inplace_mode_runs_the_turn_here_with_only_its_variables(self):  # the self-hosted bundle: the agent container is the sandbox
        import os, subprocess, unittest.mock as M
        env_file = Path(self.root) / 'turn-2.env'; work = Path(self.root) / 'work'; work.mkdir()
        with M.patch.object(RA, 'INPLACE', True):
            cmd = RA.sandbox_cmd('ra-x-2', ['/usr/local/bin/claude', '-p', 'hi'], {'ANTHROPIC_API_KEY': 'sk-secret', 'PATH': '/evil', 'SECRET_X': 'no'},
                                 str(work), [], env_file)
            codex = RA.sandbox_cmd('ra-x-3', ['/x/codex', 'exec', '--json'], {'CODEX_HOME': '/h'}, str(work), [], Path(self.root) / 'c.env', entrypoint='codex')
        self.assertEqual(cmd[:4], [sys.executable, '-I', RA.INPLACE_RUNNER, str(env_file)])
        self.assertEqual(cmd[4:], [str(work), '/usr/local/bin/claude', '-p', 'hi'])
        self.assertEqual(codex[5:], [RA.CODEX_BIN, 'exec', '--json'])
        self.assertNotIn('sk-secret', ' '.join(cmd)); self.assertNotIn('docker', cmd)
        # the runner: the program sees the env file's variables and a fresh HOME, runs in the workdir; the env file is gone
        probe = [sys.executable, '-c', 'import os,json; print(json.dumps({k: os.environ.get(k) for k in ("ANTHROPIC_API_KEY","SECRET_X","HOME")}), os.getcwd())']
        out = subprocess.run(cmd[:5] + probe, capture_output=True, text=True, env={**os.environ, 'SECRET_X': 'leak'}, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        seen, cwd = json.loads(out.stdout.split(' ', 1)[0] if False else out.stdout.rsplit(' ', 1)[0]), out.stdout.rsplit(' ', 1)[1].strip()
        self.assertEqual(seen['ANTHROPIC_API_KEY'], 'sk-secret'); self.assertIsNone(seen['SECRET_X'])  # nothing else from this process
        self.assertTrue(seen['HOME'] and not Path(seen['HOME']).exists())  # removed after the turn
        self.assertEqual(Path(cwd).resolve(), work.resolve()); self.assertFalse(env_file.exists())

    def test_brain_spec_carries_the_sandbox_flag(self):
        b = {'profile': 'brain_' + '0' * 32, 'auth': 'credentials_file', 'tools': []}
        self.assertNotIn('sandbox', RA.brain_spec(b))
        self.assertTrue(RA.brain_spec({**b, 'sandbox': True})['sandbox'])

    def test_sandboxed_sessions_drop_host_only_skills(self):
        make(self.root, 'chrome', {'tools': ['Bash'], 'allow': ['Bash(python3 /opt/grid/panel.py:*)'], 'requires': ['/opt/grid/panel.py'], 'hooks': ['browse_url']})
        make(self.root, 'mailer', {'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/run.py:*)']})
        host = S.policy(['chrome', 'mailer'], True, None, self.root)
        box = S.policy(['chrome', 'mailer'], True, None, self.root, sandbox=True)
        self.assertIn('Bash(python3 /opt/grid/panel.py:*)', host['allow']); self.assertEqual(host['hooks'], {'browse_url'})
        self.assertFalse(any('/opt/grid' in r for r in box['allow'])); self.assertEqual(box['hooks'], set())
        self.assertTrue(any('run.py' in r for r in box['allow']))  # skills in their own folder still work


if __name__ == '__main__':
    unittest.main()


class SkillApiTest(unittest.TestCase):  # where skill tokens may be sent: https, this host, or the bundle's API inside Docker
    def test_only_https_localhost_or_the_bundles_api(self):
        import os, unittest.mock as M
        with tempfile.TemporaryDirectory() as root:
            make(root, 'automations', {'agent_only': True, 'tools': ['Bash'], 'allow': [], 'grants': ['automation']})
            env = lambda api, inside='': (M.patch.dict(os.environ, {'RA_SKILL_API': inside}),
                                          {'PALVERSE_API': api, 'PALVERSE_TOKEN_AUTOMATION': 'pvs_t'})
            for api, inside, kept in (('https://team.example.com', '', True), ('http://localhost:8080', '', True), ('http://api', 'http://api', True),
                                      ('http://api', '', False), ('http://evil.example', 'http://api', False)):
                patch, se = env(api, inside)
                with patch: pol = S.policy(['automations'], True, se, root=root)
                self.assertEqual(pol['env'].get('PALVERSE_API') == api, kept, (api, inside))
