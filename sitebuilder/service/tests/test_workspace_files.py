"""An agent's workspace files for its owner: nothing outside work/ is ever read or written, export and import round-trip."""
import asyncio, io, json, os, stat, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parents[1]))
import remote_agents as RA, workspace_files as WF


def zipped(files, **kw):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items(): z.writestr(k, v)
    return b.getvalue()


class Files(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.root = Path(os.path.realpath(self.t.name)); self.a = self.root / 'agent'; self.w = self.a / 'work'
        (self.w / 'notes' / 'deep').mkdir(parents=True); (self.w / 'AGENT.md').write_text('hi'); (self.w / 'notes' / 'a.txt').write_text('A')
        (self.w / 'notes' / 'deep' / 'ảnh 1.txt').write_text('B' * 1000); (self.w / '.hidden').write_text('x')
        self.secret = self.root / 'secret.txt'; self.secret.write_text('TOP SECRET')
        (self.root / 'outside').mkdir(); (self.root / 'outside' / 'k.txt').write_text('TOP SECRET')
    def tearDown(self): self.t.cleanup()
    def put(self, data): p = self.root / 'in.zip'; p.write_bytes(data); return p
    def code(self, fn, *a):
        with self.assertRaises(WF.WsError) as e: r = fn(*a); list(r[-1]) if isinstance(r, tuple) else None
        return e.exception.code

    def test_list_and_read(self):
        d = WF.overview(self.a)
        self.assertEqual([(e['name'], e['dir']) for e in d['entries']], [('notes', True), ('AGENT.md', False)])  # folders first, hidden left out
        self.assertEqual((d['folders'], d['files'], d['bytes']), (['notes', 'notes/deep'], 3, 1003))
        self.assertEqual([e['name'] for e in WF.overview(self.a, 'notes/deep')['entries']], ['ảnh 1.txt'])
        name, size, it = WF.read(self.a, 'notes/a.txt'); self.assertEqual((name, size, b''.join(it)), ('a.txt', 1, b'A'))
        self.assertEqual(WF.overview(self.root / 'nobody')['entries'], [])
        self.assertEqual((self.code(WF.overview, self.a, 'nope'), self.code(WF.read, self.a, 'notes'), self.code(WF.read, self.a, 'x')), (404, 404, 404))

    def test_edit_rename_delete_and_agent_md_stays(self):  # Workspace: text files are opened, saved, renamed and deleted
        self.assertEqual(WF.text_file(self.a, 'notes/a.txt'), ('A', 1))
        WF.write_text(self.a, 'notes/a.txt', 'Hello ✓'); self.assertEqual(WF.text_file(self.a, 'notes/a.txt')[0], 'Hello ✓')
        (self.w / 'pic.bin').write_bytes(b'\x89PNG\0\0data'); self.assertEqual(self.code(WF.text_file, self.a, 'pic.bin'), 415)
        (self.w / 'big.txt').write_bytes(b'x' * (WF.TEXT_MAX + 1)); self.assertEqual(self.code(WF.text_file, self.a, 'big.txt'), 413)
        self.assertEqual(WF.rename(self.a, 'notes/a.txt', 'b.txt'), 'notes/b.txt'); self.assertTrue((self.w / 'notes' / 'b.txt').exists())
        self.assertEqual(self.code(WF.rename, self.a, 'notes/b.txt', 'deep'), 409)  # never over something that exists
        for bad in ('x/y', '.env', '', ' b'): self.assertEqual(self.code(WF.rename, self.a, 'notes/b.txt', bad), 400, bad)
        self.assertEqual(self.code(WF.rename, self.a, 'AGENT.md', 'notes.md'), 409)  # the instructions keep their name
        self.assertEqual(self.code(WF.rename, self.a, 'big.txt', 'AGENT.md'), 409)  # and nothing else takes it
        self.assertEqual(self.code(WF.delete, self.a, 'AGENT.md'), 409); self.assertTrue((self.w / 'AGENT.md').exists())
        self.assertEqual(self.code(WF.delete, self.a, 'notes'), 400)  # folders are not deleted here
        WF.delete(self.a, 'notes/b.txt'); self.assertFalse((self.w / 'notes' / 'b.txt').exists())
        os.symlink(self.secret, self.w / 'link.txt'); WF.delete(self.a, 'link.txt')  # a link is removed, never followed
        self.assertTrue(self.secret.exists()); self.assertEqual(self.code(WF.delete, self.a, '../secret.txt'), 400)
        self.assertEqual(self.code(WF.rename, self.a, '../secret.txt', 'x.txt'), 400); self.assertTrue(self.secret.exists())

    def test_never_leaves_the_workspace(self):
        for p in ('../secret.txt', '/etc/passwd', 'notes/../../secret.txt', '.hidden', 'a\0b', 'a\\b', 5): self.assertEqual(self.code(WF.read, self.a, p), 400, p)
        os.symlink(self.secret, self.w / 'link.txt'); os.symlink(self.root / 'outside', self.w / 'out'); os.mkfifo(self.w / 'pipe')
        self.assertEqual([e['name'] for e in WF.overview(self.a)['entries']], ['notes', 'AGENT.md'])
        self.assertEqual([self.code(WF.read, self.a, p) for p in ('link.txt', 'out/k.txt', 'pipe')], [404] * 3); self.assertEqual(self.code(WF.overview, self.a, 'out'), 404)
        z = b''.join(WF.export(self.a)[1]); self.assertNotIn(b'TOP SECRET', z); self.assertEqual(len(zipfile.ZipFile(io.BytesIO(z)).namelist()), 5)
        # importing over a link replaces the link, never what it points to; a linked folder is not entered
        r = WF.import_zip(self.a, '', self.put(zipped({'link.txt': 'mine', 'out/k.txt': 'mine'})), True)
        self.assertEqual((self.secret.read_text(), (self.root / 'outside' / 'k.txt').read_text()), ('TOP SECRET', 'TOP SECRET'))
        self.assertEqual(((self.w / 'link.txt').read_text(), (self.w / 'link.txt').is_symlink(), r['clash']), ('mine', False, ['out/k.txt']))
        # work/ itself swapped for a link
        os.rename(self.w, self.a / 'old'); os.symlink(self.root / 'outside', self.w)
        self.assertEqual(self.code(WF.read, self.a, 'k.txt'), 404); self.assertEqual(WF.overview(self.a)['entries'], [])

    def test_agent_md_is_not_followed(self):
        (self.w / 'AGENT.md').unlink(); os.symlink(self.secret, self.w / 'AGENT.md')
        self.assertIsNone(WF.read_text(self.a, 'AGENT.md')); self.assertIsNone(RA.snapshot_agent_md(self.a, 'x'))
        WF.write_text(self.a, 'AGENT.md', 'new'); self.assertEqual((self.secret.read_text(), (self.w / 'AGENT.md').read_text()), ('TOP SECRET', 'new'))

    def test_export_import_round_trip(self):
        (self.w / 'empty').mkdir()
        name, it = WF.export(self.a); z = b''.join(it); self.assertIsNone(zipfile.ZipFile(io.BytesIO(z)).testzip())
        b = self.root / 'b'; b.mkdir()
        self.assertEqual(WF.import_zip(b, '', self.put(z), False)['added'], 3)
        self.assertEqual((b / 'work/notes/deep/ảnh 1.txt').read_text(), 'B' * 1000); self.assertTrue((b / 'work/empty').is_dir())
        name, it = WF.export(self.a, 'notes'); self.assertEqual((name, sorted(zipfile.ZipFile(io.BytesIO(b''.join(it))).namelist())), ('notes', ['a.txt', 'deep/', 'deep/ảnh 1.txt']))

    def test_replace_or_keep(self):
        z = self.put(zipped({'notes/a.txt': 'NEW', 'notes/b.txt': 'b', 'notes/deep': 'a file where a folder is', '.git/x': '1', '__MACOSX/y': '1'}))
        r = WF.import_zip(self.a, '', z, False)
        self.assertEqual((r['added'], r['replaced'], r['kept'], r['left_out'], r['clash']), (1, 0, 1, 2, ['notes/deep'])); self.assertEqual((self.w / 'notes/a.txt').read_text(), 'A')
        r = WF.import_zip(self.a, '', z, True); self.assertEqual((r['added'], r['replaced'], r['kept']), (0, 2, 0)); self.assertEqual((self.w / 'notes/a.txt').read_text(), 'NEW')
        self.assertTrue((self.w / 'notes/deep/ảnh 1.txt').exists())  # what the zip does not have stays
        WF.import_zip(self.a, 'new/place', z, True); self.assertTrue((self.w / 'new/place/notes/b.txt').exists())
        self.assertFalse([p for p in self.w.rglob('.import-*')])

    def test_bad_zips(self):
        before = sorted(map(str, self.w.rglob('*')))
        for files in ({'ok.txt': '1', '../evil.txt': 'x'}, {'/abs.txt': 'x'}, {'a/../../b': 'x'}): self.assertEqual(self.code(WF.import_zip, self.a, '', self.put(zipped(files)), True), 400)
        self.assertEqual(self.code(WF.import_zip, self.a, '', self.put(b'not a zip'), True), 400); self.assertEqual(self.code(WF.import_zip, self.a, '', self.put(zipped({'.x': '1'})), True), 400)
        with mock.patch.object(WF, 'UNZIP_BYTES', 10): self.assertEqual(self.code(WF.import_zip, self.a, '', self.put(zipped({'big': 'x' * 99})), True), 413)
        with mock.patch.object(WF, 'UNZIP_FILES', 1): self.assertEqual(self.code(WF.import_zip, self.a, '', self.put(zipped({'a': '', 'b': ''})), True), 413)
        with mock.patch.object(WF, 'EXPORT_FILES', 1): self.assertEqual(self.code(WF.export, self.a), 413)
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            i = zipfile.ZipInfo('ln'); i.external_attr = (stat.S_IFLNK | 0o777) << 16; z.writestr(i, str(self.secret)); z.writestr('fine.txt', '1')
        self.assertEqual(before, sorted(map(str, self.w.rglob('*'))))
        self.assertEqual(WF.import_zip(self.a, '', self.put(b.getvalue()), True)['left_out'], 1); self.assertFalse(os.path.lexists(self.w / 'ln'))
        raw = bytearray(zipped({'d.txt': os.urandom(5000)})); raw[200] ^= 255
        self.assertEqual(self.code(WF.import_zip, self.a, '', self.put(bytes(raw)), True), 400); self.assertFalse((self.w / 'd.txt').exists())


class Req:
    def __init__(self, method='GET', data=b'', q=None): self.method, self.data, self.query_params = method, data if isinstance(data, bytes) else json.dumps(data).encode(), q or {}
    async def body(self): return self.data


class Service(unittest.IsolatedAsyncioTestCase):
    async def test_endpoints(self):
        import mongomock
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); (Path(tmp.name) / 'data').mkdir()
        s = RA.RemoteAgents(tmp.name, grid=object(), db=mongomock.MongoClient()['p'])
        js = lambda r: (200, r) if isinstance(r, dict) else (r.status_code, json.loads(r.body))
        self.assertEqual(js(await s.ws_list('t1', 'alex', Req()))[1]['entries'], [])
        z = zipped({'AGENT.md': 'be kind', 'n/a.txt': '1'})
        async def start(**k): return js(await s.ws_import('t1', 'alex', Req('POST', {'tenant': 't1', 'path': '', 'size': len(z), 'overwrite': True, 'by': 'Ada', **k})))
        self.assertEqual((await start(size=WF.ZIP_MAX + 1))[0], 413); self.assertEqual((await start(tenant='t2'))[0], 404); self.assertEqual((await start(path='../x'))[0], 400)
        k = (await start())[1]['id']
        one = lambda m, data=b'', t='t1', **q: s.ws_import_one(t, 'alex', k, Req(m, data, q))
        self.assertEqual(js(await one('GET', t='t2'))[0], 404)  # another workspace cannot reach it
        self.assertEqual(js(await one('PUT', z[:50], offset='0'))[1]['got'], 50); self.assertEqual(js(await one('PUT', z[:50], offset='0'))[1]['got'], 50)  # a repeated piece is fine
        self.assertEqual(js(await one('PUT', z[60:], offset='60'))[0], 409); self.assertEqual(js(await one('POST'))[0], 409)
        await one('PUT', z[50:], offset='50')
        with mock.patch.object(s, 'agent_working', lambda *a: True): self.assertEqual(js(await one('POST'))[0], 423)
        self.assertEqual(js(await one('POST'))[1]['status'], 'unpacking')
        with self.assertRaises(RA.GridError):  # no turn starts meanwhile
            with mock.patch.object(s, 'row', lambda c: {'tenant': 't1', 'agent': 'alex'}): await s.prepare('ra_x', {})
        await s.imports.all[k]['task']
        d = js(await one('GET'))[1]; self.assertEqual((d['status'], d['result']['added'], d['fresh']), ('done', 2, True)); self.assertFalse(js(await one('GET'))[1]['fresh'])
        self.assertEqual(RA.agent_md_versions(s.agent_dir('t1', 'alex'))[0]['by'], 'Ada (import)')  # the new instructions are a version
        self.assertEqual(list((Path(tmp.name) / 'data' / 'workspace-imports').iterdir()), [])
        r = await s.ws_file('t1', 'alex', Req(q={'path': 'n/a.txt'})); self.assertEqual((r.headers['content-length'], b''.join([b async for b in r.body_iterator])), ('1', b'1'))
        self.assertEqual(js(await s.ws_file('t1', '../alex', Req(q={'path': 'n/a.txt'})))[0], 400)


if __name__ == '__main__': unittest.main()


class ResetFiles(unittest.IsolatedAsyncioTestCase):  # Reset settings: every agent folder of the workspace goes, only that workspace's
    async def test_delete_tenant_agents(self):
        import mongomock
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); (Path(tmp.name) / 'data').mkdir()
        s = RA.RemoteAgents(tmp.name, grid=object(), db=mongomock.MongoClient()['p'])
        js = lambda r: (200, r) if isinstance(r, dict) else (r.status_code, json.loads(r.body))
        for t, a in (('t1', 'alex'), ('t1', 'luna'), ('t2', 'max')):
            w = s.agent_dir(t, a, create=True) / 'work'; (w / 'note.txt').write_text('x'); (w.parent / 'AGENT.md').write_text('be kind')
        s.claude.insert_one({'_id': 'ra_1', 'tenant': 't1'}); s.procs['ra_1'] = object()
        self.assertEqual(js(await s.tenant_agents_delete('t1'))[0], 409)  # one of its agents is working
        s.procs.clear()
        self.assertEqual(js(await s.tenant_agents_delete('t1')), (200, {'ok': True, 'files': 4}))
        self.assertFalse((s.agents_root / 't1').exists()); self.assertTrue((s.agents_root / 't2' / 'max' / 'work' / 'note.txt').exists())
        self.assertEqual(js(await s.tenant_agents_delete('..'))[0], 400)
