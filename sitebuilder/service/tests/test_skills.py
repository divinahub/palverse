"""Agent skills registry (skills.py): the repo's skills/ folder validates, bad manifests are refused, the session policy only
passes what an enabled skill declares. Run: python sitebuilder/service/tests/test_skills.py"""
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import skills as S

REPO_SKILLS = Path(__file__).parents[3] / 'skills'


def make(root, sid, conf, name=None, desc='Does a thing. Use when asked.'):
    d = Path(root, sid); d.mkdir(parents=True, exist_ok=True)
    (d / 'SKILL.md').write_text(f'---\nname: {name or sid}\ndescription: {desc}\n---\n# {sid}\n', encoding='utf-8')
    (d / 'palverse.json').write_text(json.dumps(conf), encoding='utf-8')
    (d / 'run.py').write_text('print(1)')
    return d


class SkillsTests(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
    def tearDown(self): self.tmp.cleanup()

    def test_repo_skills_are_valid(self):
        found, bad = S.load(REPO_SKILLS)
        self.assertEqual(bad, {}); self.assertTrue({'email'} <= set(found))
        self.assertEqual(found['email']['grants'], ['mail']); self.assertTrue(found['email']['agent_only'])
        self.assertNotIn('{dir}', json.dumps(found['email']['allow']))

    def test_catalog_has_no_paths_or_rules(self):
        make(self.root, 'tool-a', {'label': 'Tool A', 'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/run.py:*)']})
        c = S.catalog(self.root)
        self.assertEqual([p['id'] for p in c['permissions']], ['shell']); self.assertEqual(c['skills'][0]['label'], 'Tool A')
        text = json.dumps(c); self.assertNotIn('run.py', text); self.assertNotIn(self.root.replace('\\', '/'), text)

    def test_bad_manifests_are_refused(self):
        cases = {
            'wide-bash': {'tools': ['Bash'], 'allow': ['Bash']},
            'star': {'tools': ['Bash'], 'allow': ['Bash(*)']},
            'relative': {'tools': ['Bash'], 'allow': ['Bash(python3 run.py:*)']},
            'chained': {'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/run.py; rm:*)']},
            'undeclared': {'tools': ['Bash'], 'allow': ['Bash(/bin/rm -rf:*)']},
            'write-tool': {'tools': ['Write']},
            'grant': {'grants': ['billing']},
            'hook': {'hooks': ['anything']},
            'risk': {'risk': 'extreme'},
        }
        for sid, conf in cases.items(): make(self.root, sid, conf)
        make(self.root, 'misnamed', {}, name='other')
        make(self.root, 'shell', {})  # a permission id cannot be a skill
        found, bad = S.load(self.root)
        self.assertEqual(found, {}); self.assertEqual(set(bad), set(cases) | {'misnamed', 'shell'})

    def test_declared_commands_outside_the_folder_are_allowed(self):
        make(self.root, 'grid', {'tools': ['Bash'], 'requires': ['/opt/x/tool.py'],
                                 'allow': ['Bash(python3 /opt/x/tool.py:*)', 'Bash(/opt/x/.venv/bin/python /opt/x/tool.py:*)', 'Bash(sleep:*)']})
        found, bad = S.load(self.root)
        self.assertEqual(bad, {}); self.assertFalse(found['grid']['available'])  # /opt/x/tool.py is not on this machine

    def test_shell_limited_to_chosen_commands(self):
        pol = S.policy(['shell'], True, None, self.root, shell_commands=['git', 'python3', 'bad cmd', '../x'])
        self.assertNotIn('Bash', pol['allow'])  # no blanket shell
        self.assertEqual([r for r in pol['allow'] if r.startswith('Bash')], ['Bash(git)', 'Bash(git:*)', 'Bash(python3)', 'Bash(python3:*)'])
        self.assertIn('Bash', pol['tools']); self.assertIn('Read', pol['allow'])  # the tool is there, only those programs are allowed
        self.assertIn('Bash', S.policy(['shell'], True, None, self.root)['allow'])  # no list: full shell as before
        self.assertEqual([r for r in S.policy(['shell'], True, None, self.root, shell_commands=[])['allow'] if r.startswith('Bash')], [])

    def test_policy(self):
        d = make(self.root, 'mailer', {'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/run.py:*)'], 'grants': ['mail'], 'agent_only': True,
                                       'deny': ['Read(//opt/secret.env)']})
        make(self.root, 'plain', {'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/run.py:*)']})
        env = {'PALVERSE_API': 'https://palverse.io', 'PALVERSE_TOKEN_MAIL': 'pvs_x.y', 'PATH': '/evil', 'PALVERSE_TOKEN_OTHER': 'z'}
        pol = S.policy(['mailer', 'shell'], True, env, self.root)
        own = str(d.resolve()).replace('\\', '/')
        self.assertIn(f'Bash(python3 {own}/run.py:*)', pol['allow']); self.assertIn(f'Read(/{S.posix(own)}/**)', pol['allow'])
        self.assertIn('Bash', pol['allow']); self.assertIn('Write', pol['tools'])  # shell
        self.assertEqual(pol['env'], {'PALVERSE_API': 'https://palverse.io', 'PALVERSE_TOKEN_MAIL': 'pvs_x.y'})
        self.assertEqual(pol['deny'], ['Read(//opt/secret.env)']); self.assertIn(f'{own}/SKILL.md', pol['prompt'])
        # no grant, no token; agent-only skills are skipped outside an agent; bad values and hosts are dropped
        self.assertEqual(S.policy(['plain'], True, env, self.root)['env'], {})
        self.assertEqual(S.policy(['mailer'], False, env, self.root)['allow'], [])
        self.assertEqual(S.policy(['mailer'], True, {'PALVERSE_API': 'http://evil.example', 'PALVERSE_TOKEN_MAIL': 'a b'}, self.root)['env'], {})
        self.assertIsNone(S.policy([], True, env, self.root)['prompt'])
        self.assertTrue(S.known(['mailer', 'shell', 'website'], self.root)); self.assertFalse(S.known(['root'], self.root))

    def test_mcp_skill(self):
        secrets = Path(self.root, '_secrets'); secrets.mkdir()
        old = S.MCP_SECRETS; S.MCP_SECRETS = str(secrets)
        try:
            make(self.root, 'social', {'mcp': {'url': 'https://mcp.example.com/mcp', 'secret': 'social'}})
            make(self.root, 'open-mcp', {'mcp': {'url': 'https://mcp.example.com/open'}})
            for sid, mcp in {'mcp-http': {'url': 'http://mcp.example.com/mcp'}, 'mcp-query': {'url': 'https://x.example/mcp?k=1'},
                             'mcp-extra': {'url': 'https://x.example/mcp', 'headers': {}}, 'mcp-secret': {'url': 'https://x.example', 'secret': '../x'}}.items():
                make(self.root, sid, {'mcp': mcp})
            found, bad = S.load(self.root)
            self.assertEqual(set(bad), {'mcp-http', 'mcp-query', 'mcp-extra', 'mcp-secret'})
            self.assertFalse(found['social']['available']); self.assertTrue(found['open-mcp']['available'])
            self.assertTrue(next(s for s in S.catalog(self.root)['skills'] if s['id'] == 'social')['mcp'])
            self.assertNotIn('token', json.dumps(S.catalog(self.root)))
            pol = S.policy(['social', 'open-mcp'], True, None, self.root)
            self.assertIn('mcp__social', pol['allow']); self.assertIn('mcp__open-mcp', pol['allow']); self.assertIn('Read', pol['tools'])
            self.assertEqual(S.mcp_config(pol['mcp']), {'mcpServers': {'open-mcp': {'type': 'http', 'url': 'https://mcp.example.com/open'}}})
            (secrets / 'social.token').write_text('abc_DEF-123\n')
            self.assertEqual(S.mcp_config(pol['mcp'])['mcpServers']['social'],
                             {'type': 'http', 'url': 'https://mcp.example.com/mcp', 'headers': {'Authorization': 'Bearer abc_DEF-123'}})
            self.assertIsNone(S.policy(['plain-none'], True, None, self.root)['mcp'] or None)
            make(self.root, 'keyed', {'mcp': {'url': 'https://api.example.com/v1/mcp', 'secret': 'keyed', 'header': 'xi-api-key'}})
            (secrets / 'keyed.token').write_text('sk_1')
            self.assertEqual(S.mcp_config(S.policy(['keyed'], True, None, self.root)['mcp'])['mcpServers']['keyed']['headers'], {'xi-api-key': 'sk_1'})
            make(self.root, 'bad-header', {'mcp': {'url': 'https://x.example/mcp', 'secret': 's', 'header': 'X: y'}})
            self.assertIn('bad-header', S.load(self.root)[1])
        finally: S.MCP_SECRETS = old

    def test_new_skill_is_picked_up_without_restart(self):
        self.assertEqual(S.load(self.root)[0], {})
        make(self.root, 'later', {})
        self.assertIn('later', S.load(self.root)[0])




class WorkspaceSkillsTests(unittest.TestCase):  # skills written in a workspace and shared by its agents (docs/agent-skills.md)
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); base = Path(self.tmp.name)
        self.sys, self.tdir, self.work = base / 'sys', base / 'tenant-skills' / 't1', base / 'work'
        make(self.sys, 'email', {'label': 'Email', 'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/run.py:*)'], 'agent_only': True})
    def tearDown(self): self.tmp.cleanup()

    def draft(self, name='report', conf=None, extra=None):
        d = make(self.work / 'skills', name, conf if conf is not None else {'label': 'Report', 'tools': ['Bash'], 'allow': ['Bash(python3 {dir}/run.py:*)']})
        for k, v in (extra or {}).items(): (d / k).parent.mkdir(parents=True, exist_ok=True); (d / k).write_text(v)
        return d

    def test_install_list_policy_and_remove(self):
        got = S.install_tenant(self.draft(extra={'refs/notes.md': 'x', '.secret': 'k'}), self.tdir)
        self.assertEqual((got['id'], got['workspace'], got['updated']), ('ws-report', True, False))
        self.assertFalse((self.tdir / 'report' / '.secret').exists()); self.assertTrue((self.tdir / 'report' / 'refs' / 'notes.md').exists())
        self.assertEqual([x['id'] for x in S.tenant_catalog(self.tdir)['skills']], ['ws-report'])
        pol = S.policy(['ws-report'], True, root=self.sys, tenant_dir=self.tdir)
        self.assertTrue(any(r.startswith('Bash(python3 ') and r.endswith('/report/run.py:*)') for r in pol['allow']))
        self.assertIn('(a workspace skill)', pol['prompt']); self.assertIn('by their full path', pol['prompt'])
        self.assertEqual(S.policy(['ws-report'], True, root=self.sys)['allow'], [])  # another workspace: not there
        self.assertEqual(S.policy(['ws-report'], False, root=self.sys, tenant_dir=self.tdir)['allow'], [])  # agents only
        limited = S.policy(['ws-report'], True, root=self.sys, tenant_dir=self.tdir, shell_commands=['git'])
        self.assertFalse(any(r.startswith('Bash(python3') for r in limited['allow']))  # a limited Shell: instructions only
        self.assertTrue(any(r.startswith('Read(') for r in limited['allow']))
        self.assertTrue(S.install_tenant(self.draft(), self.tdir)['updated'])
        self.assertTrue(S.remove_tenant(self.tdir, 'report')); self.assertFalse(S.remove_tenant(self.tdir, 'report'))
        self.assertEqual(S.tenant_catalog(self.tdir)['skills'], [])

    def test_plain_claude_skill_without_palverse_json(self):
        d = self.draft('notes'); (d / 'palverse.json').unlink()
        got = S.install_tenant(d, self.tdir)
        self.assertEqual(got['id'], 'ws-notes')
        pol = S.policy(['ws-notes'], True, root=self.sys, tenant_dir=self.tdir)
        self.assertEqual(pol['tools'], {'Read'}); self.assertEqual(len(pol['allow']), 1)

    def test_refused(self):
        cases = {'grants': {'grants': ['mail']}, 'hooks': {'hooks': ['screenshot']}, 'requires': {'requires': ['/usr/bin/git']},
                 'mcp': {'mcp': {'url': 'https://x.example/mcp'}}, 'outside': {'tools': ['Bash'], 'allow': ['Bash(/bin/rm:*)']}}
        for name, conf in cases.items():
            with self.subTest(name):
                with self.assertRaises(S.SkillError): S.install_tenant(self.draft('bad-' + name, conf), self.tdir)
        self.assertFalse(self.tdir.exists() and any(p for p in self.tdir.iterdir() if not p.name.startswith('.')))
        d = self.draft('linked'); (d / 'link').symlink_to('/etc/passwd')
        with self.assertRaises(S.SkillError): S.install_tenant(d, self.tdir)
        with self.assertRaises(S.SkillError): S.install_tenant(self.draft('Bad_Name'), self.tdir)
        big = self.draft('big'); (big / 'blob.bin').write_bytes(b'0' * (S.TENANT_MAX_FILE + 1))
        with self.assertRaises(S.SkillError): S.install_tenant(big, self.tdir)

    def test_bad_update_keeps_the_installed_copy(self):
        S.install_tenant(self.draft(), self.tdir)
        with self.assertRaises(S.SkillError): S.install_tenant(self.draft(conf={'grants': ['mail']}), self.tdir)
        self.assertEqual([x['id'] for x in S.tenant_catalog(self.tdir)['skills']], ['ws-report'])

    def test_system_skills_cannot_take_the_prefix_and_known_accepts_ws_ids(self):
        make(self.sys, 'ws-fake', {'label': 'x'})
        self.assertIn('ws-fake', S.load(self.sys)[1])
        self.assertTrue(S.known(['email', 'ws-anything'], self.sys)); self.assertFalse(S.known(['ws-Bad!'], self.sys))


if __name__ == '__main__':
    unittest.main()


class BridgeManualsTest(unittest.TestCase):  # Codex's palverse_skills bridge: a skill without a script (composio: MCP tools) still has its manual
    def test_instructions_of_a_skill_without_a_script(self):
        import json, subprocess, sys, tempfile
        with tempfile.TemporaryDirectory() as d:
            man = Path(d) / 'SKILL.md'; man.write_text('# Composio\nUse the mcp__composio__ tools.')
            reqs = [{'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'},
                    {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'instructions', 'arguments': {'skill': 'composio'}}},
                    {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'instructions', 'arguments': {'skill': 'nope'}}}]
            out = subprocess.run([sys.executable, '-I', str(REPO_SKILLS / 'codex_bridge.py'), '{}', '[]', json.dumps({'composio': str(man)})],
                                 input='\n'.join(json.dumps(r) for r in reqs) + '\n', capture_output=True, text=True, timeout=30).stdout.splitlines()
            tools, ok, bad = (json.loads(l)['result'] for l in out)
            self.assertEqual([t['name'] for t in tools['tools']], ['instructions'])  # no run: it has no script
            self.assertEqual(tools['tools'][0]['inputSchema']['properties']['skill']['enum'], ['composio'])
            self.assertFalse(ok['isError']); self.assertIn('mcp__composio__', ok['content'][0]['text'])
            self.assertTrue(bad['isError'])
