"""Owner/admin "Reset settings": channels & brains cleared, every staff fired but Alex, office look back to defaults; data kept."""
import ast, types, unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]

class Coll:
    """Tiny in-memory Mongo collection: equality and $in filters, $set/$unset updates."""
    def __init__(self, docs=()): self.docs = [dict(d) for d in docs]
    @staticmethod
    def hit(d, q): return all(d.get(k) in v['$in'] if isinstance(v, dict) and '$in' in v else d.get(k) == v for k, v in q.items())
    async def find_one(self, q, proj=None): return next((dict(d) for d in self.docs if self.hit(d, q)), None)
    def find(self, q, proj=None):
        rows = [d for d in self.docs if self.hit(d, q)]
        async def gen():
            for d in rows: yield d
        return gen()
    async def _upd(self, q, u, many, upsert=False):
        rows = [d for d in self.docs if self.hit(d, q)][: None if many else 1]
        if not rows and upsert: d = dict(q); self.docs.append(d); rows = [d]
        for d in rows:
            d.update(u.get('$set', {}))
            for k in u.get('$unset', {}): d.pop(k, None)
    async def update_one(self, q, u, upsert=False): await self._upd(q, u, False, upsert)
    async def update_many(self, q, u): await self._upd(q, u, True)
    async def delete_many(self, q): self.docs = [d for d in self.docs if not self.hit(d, q)]

class WorkspaceResetTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.torn = []
        tg = types.SimpleNamespace(teardown=self._teardown)
        self.W = Coll([{'id': 'w1', 'tenant_id': 't1', 'staff': 'web-t1', 'channel': {'type': 'telegram'}, 'brain': {'tools': ['shell']}},
                       {'id': 'w9', 'tenant_id': 't9', 'staff': 'x9', 'channel': {'type': 'telegram'}}])
        self.C = Coll([{'wid': 'w1'}, {'wid': 'w9'}])
        self.TEN = Coll([{'id': 't1', 'name': 'Northwind', 'settings': {'theme': 'cyber', 'metrics': {'a': 1}}, 'departments': [{'id': 'd'}], 'default_staff': 1}])
        self.SBH = Coll([{'tenant_id': 't1', 'bot': 'web-t1', 'status': 'active'}, {'tenant_id': 't9', 'bot': 'x9', 'status': 'active'}])
        self.SBJ, self.BA, self.BT, self.INV = Coll(), Coll(), Coll([{'bot': 'web-t1', 'revoked': False}]), Coll()
        self.ISS = Coll([{'tenant_id': 't1', 'id': 1}])
        db = types.SimpleNamespace(agent_automations=Coll([{'tenant_id': 't1'}]), skill_tokens=Coll([{'tenant_id': 't1'}]), transcript_hires=Coll())
        self.BOTS = [{'id': 'web-t1', 'name': 'Website Builder', 'tenant': 't1'}, {'id': 'x9', 'name': 'Other', 'tenant': 't9'}]
        self.BOT_T = {'web-t1': 't1', 'x9': 't9'}
        self.seeded = []
        tree = ast.parse((ROOT / 'app.py').read_text())
        node = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'reset_workspace')
        self.env = {'J': lambda c, b: (c, b), 'OWNER_EMAIL': 'captain@palverse.test', 'now_ms': lambda: 5, 'sys': __import__('sys'), '__name__': __name__,
                    '_s': lambda v, n: str(v).strip()[:n] if v is not None else '', 'print': lambda *a, **k: None,
                    'TEN': self.TEN, 'SBJ': self.SBJ, 'SB_ACTIVE': ('queued', 'running'), 'SBH': self.SBH, 'INH': Coll(), 'VMH': Coll(), 'FPH': Coll(),
                    'BA': self.BA, 'BT': self.BT, 'INV': self.INV, 'db': db,
                    'SWR': types.SimpleNamespace(W=lambda A: self.W, C=lambda A: self.C, CHANNELS={'telegram': tg}),
                    'tbots': lambda T: [b for b in self.BOTS if self.BOT_T.get(b['id']) == T], 'archive_local': self._archive,
                    'SELF_HOSTED': False, 'std_settings': self._std, 'seed_default_staff': self._seed, 'broadcast': lambda *a: None, 'activity': self._activity}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'app.py', 'exec'), self.env)
        self.reset = self.env['reset_workspace']

    async def _teardown(self, A, w): self.torn.append(w['id'])
    def _archive(self, bid): self.BOTS[:] = [b for b in self.BOTS if b['id'] != bid]; self.BOT_T.pop(bid, None)
    async def _std(self): return {'look': 'robot', 'theme': 'night', 'ws': 'office', 'style': 'cartoon'}
    async def _seed(self, T):
        t = await self.TEN.find_one({'id': T}); self.assertNotIn('default_staff', t)  # marker cleared first, so Alex is added again
        self.seeded.append(T)
    async def _activity(self, T, fresh=False): return {}

    async def test_member_and_wrong_name_change_nothing(self):
        self.assertEqual((await self.reset('t1', 'member', 'bob@t1.test', 'Northwind'))[0], 403)
        self.assertEqual((await self.reset('t1', 'owner', 'ada@t1.test', 'Typing'))[0], 400)
        self.assertEqual(len(self.W.docs), 2); self.assertEqual(self.SBH.docs[0]['status'], 'active')


    async def test_reset_this_workspace_only(self):
        code, body = await self.reset('t1', 'admin', 'zoe@t1.test', ' northwind ')
        self.assertEqual(code, 200)
        self.assertEqual((body['fired'], body['channels'], self.torn), (['web-t1'], 1, ['w1']))
        self.assertEqual([w['id'] for w in self.W.docs], ['w9']); self.assertEqual(self.C.docs, [{'wid': 'w9'}])
        self.assertTrue(self.BA.docs[0]['archived']); self.assertTrue(self.BT.docs[0]['revoked'])
        t = self.TEN.docs[0]
        self.assertEqual(t['settings'], {'look': 'robot', 'theme': 'night', 'ws': 'office', 'style': 'cartoon', 'updated': 5})
        self.assertNotIn('onboarding_pending', t); self.assertNotIn('departments', t)
        self.assertEqual(self.seeded, ['t1'])
        self.assertEqual(self.ISS.docs, [{'tenant_id': 't1', 'id': 1}])  # issues untouched
        self.assertIn('x9', self.BOT_T)

    async def test_existing_alex_is_kept(self):
        self.BOTS.append({'id': 'alex-t1', 'name': 'Business Owner', 'tenant': 't1', 'default': True}); self.BOT_T['alex-t1'] = 't1'
        code, body = await self.reset('t1', 'owner', 'ada@t1.test', 'Northwind')
        self.assertEqual((code, body['fired']), (200, ['web-t1']))
        self.assertIn('alex-t1', self.BOT_T); self.assertEqual(self.seeded, [])
        self.assertEqual(self.TEN.docs[0]['default_staff'], 1)

if __name__ == '__main__':
    unittest.main()
