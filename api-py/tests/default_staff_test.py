"""A new workspace starts with exactly one AI staff, Alex (Business Owner), seeded once."""
import ast, unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]

class DefaultStaffTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bots, self.tenants, self.models = [], {'t1': {'id': 't1'}}, []
        tree = ast.parse((ROOT / 'app.py').read_text())
        nodes = [n for n in tree.body if (isinstance(n, ast.AsyncFunctionDef) and n.name == 'seed_default_staff')
                 or (isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'DEFAULT_STAFF' for t in n.targets))]
        self.env = {'re': __import__('re'), 'CTRL': __import__('re').compile(r'[\x00-\x1f\x7f]'), 'now_ms': lambda: 1, 'BOTS': [], 'BOT_T': {'alex-t2': 'other'}, 'ARCH': {},
                    'TEN': self.Ten(self), 'XB': self.Xb(self), 'MA': self.Ma(self), 'add_bot': self._add}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'app.py', 'exec'), self.env)
        self.seed = self.env['seed_default_staff']

    class Ten:
        def __init__(s, t): s.t = t
        async def find_one_and_update(s, q, u):
            d = s.t.tenants.get(q['id'])
            if not d or 'default_staff' in d: return None
            d.update(u['$set']); return d
    class Xb:
        def __init__(s, t): s.t = t
        async def insert_one(s, doc): s.t.bots.append(doc)
    class Ma:
        def __init__(s, t): s.t = t
        async def update_one(s, q, u, upsert=False): s.t.models.append(u['$setOnInsert'])
    def _add(self, b): self.env['BOTS'].append(b); self.env['BOT_T'][b['id']] = b['tenant']

    async def test_seeds_only_alex_once(self):
        b = await self.seed('t1')
        self.assertEqual((b['name'], b['staffList'], b['tenant']), ('Business Owner', [{'name': 'Alex'}], 't1'))
        self.assertTrue(b['custom'] and b['default'])
        self.assertEqual(len(self.bots), 1)
        self.assertEqual(self.models, [{'staff': 'Alex', 'model': 'm1'}])
        self.env['BOTS'].clear(); self.env['BOT_T'].pop(b['id'])  # Alex fired: not added back
        self.assertIsNone(await self.seed('t1'))
        self.assertEqual(len(self.bots), 1)

    async def test_the_name_chosen_at_setup(self):  # the self-hosted edition: the owner names the boss
        b = await self.seed('t1', '  Mia  Tran ')
        self.assertEqual((b['id'], b['name'], b['staffList'], b['default']), ('mia-tran-t1', 'Business Owner', [{'name': 'Mia Tran'}], True))
        self.assertEqual(self.models, [{'staff': 'Mia Tran', 'model': 'm1'}])

    async def test_unknown_workspace_and_id_clash(self):
        self.assertIsNone(await self.seed('nope'))
        self.tenants['t2'] = {'id': 't2'}
        b = await self.seed('t2')
        self.assertEqual(b['id'], 'alex-t2-2')

if __name__ == '__main__':
    unittest.main()
