"""Platform console (tenant_admin.py): defaults, saved permissions, Shell command lists, owner change, access, plan."""
import re, sys, types, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import tenant_admin as TA


class Coll:
    def __init__(self, docs=()): self.docs = [dict(d) for d in docs]
    @staticmethod
    def hit(d, q): return all(d.get(k) == v for k, v in q.items())
    async def find_one(self, q, proj=None): return next((dict(d) for d in self.docs if self.hit(d, q)), None)
    def find(self, q, proj=None):
        rows = [dict(d) for d in self.docs if self.hit(d, q)]
        class Cur:
            def sort(self, *a): return self
            def __aiter__(self): return self._g()
            async def _g(self):
                for d in rows: yield d
        return Cur()
    async def count_documents(self, q): return sum(self.hit(d, q) for d in self.docs)
    async def update_one(self, q, u, upsert=False):
        d = next((d for d in self.docs if self.hit(d, q)), None)
        if d is None:
            if not upsert: return
            d = dict(q); d.update(u.get('$setOnInsert', {})); self.docs.append(d)
        d.update(u.get('$set', {}))
        for k in u.get('$unset', {}): d.pop(k, None)
        for k, v in u.get('$inc', {}).items(): d[k] = d.get(k, 0) + v
    async def delete_one(self, q): self.docs = [d for d in self.docs if not self.hit(d, q)]


class Req:
    def __init__(self, body): self.body = body


class ConsoleTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.TEN = Coll([{'id': 'acme', 'name': 'Acme', 'owner_email': 'old@acme.test', 'created': 2}, {'id': 'palverse-hq', 'name': 'HQ', 'owner_email': 'cap@pv.test', 'created': 1}])
        self.MEM = Coll([{'tenant_id': 'acme', 'email': 'old@acme.test', 'role': 'owner', 'status': 'active'}])
        self.BAC = Coll([{'tenant_id': 'acme', 'plan': 'free'}])
        self.log = []
        async def plan_exempt(T): return T == 'palverse-hq' or bool((await self.TEN.find_one({'id': T}) or {}).get('plan_exempt'))
        async def bill_cfg(): return {'plans': [{'id': 'free', 'name': 'Free'}, {'id': 'pro', 'name': 'Pro'}]}
        async def bill_acct(T): return await self.BAC.find_one({'tenant_id': T})
        async def bill_log(T, kind, ref, note, by=None): self.log.append((kind, ref))
        async def jbody(req): return req.body
        self.A = types.SimpleNamespace(TEN=self.TEN, MEM=self.MEM, BAC=self.BAC, ADMIN_T='palverse-hq', plan_exempt=plan_exempt, bill_cfg=bill_cfg,
                                       bill_acct=bill_acct, bill_log=bill_log, bill_month=lambda n: n + 30, jbody=jbody, now_ms=lambda: 10,
                                       J=lambda c, b: (c, b), _s=lambda v, n: str(v or '').strip()[:n], tbots=lambda T: [],
                                       EMAIL_RE=re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$'))
        self.put = lambda T, what, body: TA.api(self.A, Req(body), f'/api/admin/tenants/{T}/{what}', 'PUT', 'cap@pv.test')

    def test_defaults(self):
        cust, ours = TA.effective(None, False), TA.effective(None, True)
        self.assertTrue(all(cust['hire'].values()) and all(cust['brains'].values()))
        self.assertEqual(cust['channels'], {'telegram': True, 'whatsapp': False, 'zalo': False, 'facebook': False, 'ingest': False})
        self.assertEqual((cust['shell']['mode'], ours['shell']['mode']), ('off', 'full'))
        self.assertTrue(all(ours['channels'].values()))

    def test_clean_rejects_bad_shell(self):
        with self.assertRaises(ValueError): TA.clean({'shell': {'mode': 'list', 'commands': []}})
        with self.assertRaises(ValueError): TA.clean({'shell': {'mode': 'list', 'commands': ['rm -rf /']}})
        with self.assertRaises(ValueError): TA.clean({'shell': {'mode': 'root'}})
        self.assertEqual(TA.clean({'shell': {'mode': 'list', 'commands': ['git', 'git', 'ls']}, 'hire': {'insights': 0, 'nope': 1}}),
                         {'shell': {'mode': 'list', 'commands': ['git', 'ls']}, 'hire': {'insights': False}})

    async def test_permissions_saved_and_merged(self):
        code, row = await self.put('acme', 'perms', {'shell': {'mode': 'list', 'commands': ['git', 'python3']}, 'channels': {'whatsapp': True}})
        self.assertEqual(code, 200)
        self.assertEqual(row['perms']['shell'], {'mode': 'list', 'commands': ['git', 'python3']})
        code, row = await self.put('acme', 'perms', {'hire': {'videomaker': False}})  # a later save keeps the Shell list
        self.assertEqual((row['perms']['shell']['mode'], row['perms']['hire']['videomaker'], row['perms']['channels']['whatsapp']), ('list', False, True))
        self.assertFalse(await TA.allowed(self.A, 'acme', 'hire', 'videomaker'))
        self.assertEqual((await self.put('acme', 'perms', {'shell': {'mode': 'list', 'commands': ['a b']}}))[0], 400)

    async def test_owner_change_access_and_plan(self):
        code, row = await self.put('acme', 'owner', {'email': 'New@Acme.test'})
        self.assertEqual((code, row['owner_email']), (200, 'new@acme.test'))
        self.assertEqual({m['email']: m['role'] for m in self.MEM.docs}, {'old@acme.test': 'admin', 'new@acme.test': 'owner'})
        self.assertEqual((await self.put('palverse-hq', 'owner', {'email': 'x@y.test'}))[0], 409)
        self.assertEqual((await self.put('palverse-hq', 'access', {'suspended': True}))[0], 409)
        code, row = await self.put('acme', 'access', {'suspended': True}); self.assertTrue(row['suspended'] and await TA.suspended(self.A, 'acme'))
        await self.put('acme', 'perms', {'shell': {'mode': 'list', 'commands': ['git']}})

    async def test_list(self):
        code, body = await TA.api(self.A, Req(None), '/api/admin/tenants', 'GET', 'cap@pv.test')
        self.assertEqual([t['id'] for t in body['tenants']], ['acme', 'palverse-hq'])
        self.assertTrue(body['tenants'][1]['admin'] and body['tenants'][1]['unlimited'])
        self.assertIn({'id': 'unlimited', 'name': 'No limits'}, body['plans'])
        self.assertEqual(body['catalog']['shell_groups'][2], {'id': 'git', 'label': 'Git', 'commands': ['git']})


if __name__ == '__main__':
    unittest.main()
