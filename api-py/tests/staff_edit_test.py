"""AI Staffs → ✏️ / 🗑️: an owner or admin renames or deletes an agent of this workspace only.
Rename keeps the model choice; delete leaves the Business Owner, Alex (brain) and built-in products alone."""
import ast, unittest
from unittest.mock import AsyncMock
from pathlib import Path

ROOT = Path(__file__).parents[1]
FUNCS = ('apply_profile', 'rename_bot', 'rename_staff', 'fire_custom_agent')

class Coll:
    def __init__(self): self.sets, self.docs = [], {}
    async def update_one(self, q, u, upsert=False): self.sets.append((q, u)); return None
    async def update_many(self, q, u): self.sets.append((q, u)); return None
    async def find_one(self, q): return self.docs.get(q.get('staff'))
    def find(self, q, proj=None): return self._it(self.docs.get('_issues', []))
    async def _it(self, rows):
        for r in rows: yield r

class StaffEditTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bots = [
            {'id': 'sam', 'name': 'Sam', 'staffList': [{'name': 'Sam'}], 'tenant': 't1'},
            {'id': 'scout', 'name': 'Scout', 'staffList': [{'name': 'Scout'}], 'custom': True, 'tenant': 't1'},
            {'id': 'alex-t1', 'name': 'Business Owner', 'staffList': [{'name': 'Alex'}], 'custom': True, 'default': True, 'tenant': 't1'},
            {'id': 'web-t1', 'name': 'Website Builder', 'staffList': [{'name': 'Wren'}], 'tenant': 't1'},
            {'id': 'other', 'name': 'Other', 'staffList': [{'name': 'Olly'}], 'custom': True, 'tenant': 't2'},
        ]
        self.archived = []
        self.BP, self.XB, self.MA, self.BA, self.BT, self.INV, self.ISS = (Coll() for _ in range(7))
        self.MA.docs['Sam'] = {'staff': 'Sam', 'model': 'f1'}
        env = {
            'J': lambda code, body: (code, body), 'OWNER_EMAIL': 'captain@palverse.test', 're': __import__('re'),
            '_s': lambda v, n: str(v).strip()[:n] if v is not None else '',
            'BOTS': self.bots, 'BOT_T': {b['id']: b['tenant'] for b in self.bots},
            'BOT_FIELDS_OWNER': {'name': 60, 'note': 120, 'zone': 40, 'color': 9},
            'BP': self.BP, 'XB': self.XB, 'MA': self.MA, 'BA': self.BA, 'BT': self.BT, 'INV': self.INV, 'ISS': self.ISS,
            'broadcast': lambda *a: None, 'activity': self._activity, 'now_ms': lambda: 1,
            'archive_local': self.archived.append, 'sb_owned': AsyncMock(return_value=[]),  # 2026-12-14: owns no website
        }
        tree = ast.parse((ROOT / 'app.py').read_text())
        nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in FUNCS]
        self.assertEqual(sorted(n.name for n in nodes), sorted(FUNCS))
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'app.py', 'exec'), env)
        self.rename, self.fire, self.env = env['rename_staff'], env['fire_custom_agent'], env

    async def _activity(self, T, fresh=False): return {}

    async def test_rename_in_this_workspace_only(self):
        self.assertEqual((await self.rename('t1', 'member', 'bob@t1.test', 'sam', {'staff': 'Samuel'}))[0], 403)
        self.assertEqual((await self.rename('t1', 'owner', 'ada@t1.test', 'other', {'staff': 'X'}))[0], 404)
        self.assertEqual((await self.rename('t1', 'admin', 'zoe@t1.test', 'sam', {}))[0], 400)
        code, body = await self.rename('t1', 'admin', 'zoe@t1.test', 'sam', {'staff': '  Samuel '})
        self.assertEqual(code, 200)
        self.assertEqual(body['bot']['staff'], ['Samuel'])
        self.assertEqual(self.bots[0]['staffList'][0]['name'], 'Samuel')
        self.assertIn(({'bot': 'sam'}, {'$set': {'bot': 'sam', 'staff0': 'Samuel'}}), self.BP.sets)  # kept across restarts
        self.assertIn(({'staff': 'Samuel'}, {'$set': {'staff': 'Samuel', 'model': 'f1'}}), self.MA.sets)  # model choice follows the name
        self.assertEqual(self.bots[4]['staffList'][0]['name'], 'Olly')

    async def test_delete_rules(self):
        self.assertEqual((await self.fire('t1', 'member', 'bob@t1.test', 'sam'))[0], 403)
        self.assertEqual((await self.fire('t1', 'owner', 'ada@t1.test', 'other'))[0], 404)
        self.assertEqual((await self.fire('t1', 'owner', 'ada@t1.test', 'alex-t1'))[0], 409)
        self.ISS.docs['_issues'] = [{'id': 7}]
        code, body = await self.fire('t1', 'owner', 'ada@t1.test', 'sam')
        self.assertEqual(code, 409); self.assertIn('#7', body['error'])
        self.ISS.docs['_issues'] = []
        self.assertEqual(await self.fire('t1', 'owner', 'ada@t1.test', 'sam'), (200, {'ok': True, 'archived': 'sam'}))  # not custom: now allowed
        self.assertEqual((await self.fire('t1', 'admin', 'zoe@t1.test', 'scout'))[0], 200)
        self.assertEqual(self.archived, ['sam', 'scout'])

class Count:
    def __init__(self, n=0, one=None, rows=()): self.n, self.one, self.rows = n, one, list(rows)
    async def count_documents(self, q): return self.n
    async def find_one(self, q, proj=None): return self.one
    def find(self, q, proj=None): return self._it()
    async def _it(self):
        for r in self.rows: yield r

class StaffImpactTest(unittest.IsolatedAsyncioTestCase):
    """The delete popup tells the user, in numbers, what stops (and the fee that is not refunded) and what is kept."""
    async def asyncSetUp(self):
        import types
        DAY = 86400000
        self.bots = [{'id': 'ins-t1', 'name': 'Customer Insights', 'staffList': [{'name': 'Iris'}], 'tenant': 't1'},
                     {'id': 'sam', 'name': 'Sam', 'staffList': [{'name': 'Sam'}], 'tenant': 't1'}]
        self.ISS = Count(3, rows=[])
        sw = types.SimpleNamespace(W=lambda A: Count(one={'id': 'sw1', 'channel': {'type': 'telegram_bot'}}), C=lambda A: Count(2),
                                   view=lambda A, w: {'channel': {'bot_username': 'iris_bot'}})
        async def exempt(T): return False
        self.env = env = {
            'J': lambda code, body: (code, body), 'OWNER_EMAIL': 'captain@palverse.test', 'sys': __import__('sys'), '__name__': __name__,
            'BOTS': self.bots, 'BOT_T': {b['id']: b['tenant'] for b in self.bots}, 'now_ms': lambda: 1000 * DAY,
            'SBH': Count(), 'INH': Count(one={'bot': 'ins-t1', 'fee_next': 1000 * DAY + 12 * DAY + 5}), 'SBS': Count(4), 'SBJ': Count(),
            'SB_ACTIVE': ('queued',), 'BT': Count(1), 'INV': Count(0), 'SWR': sw, 'db': types.SimpleNamespace(agent_automations=Count(2)),
            'INN': Count(41), 'INE': Count(1), 'INSRC': Count(3), 'ISS': self.ISS, 'CHM': Count(1250),
            'plan_exempt': exempt, 'sb_owned': AsyncMock(return_value=[]),  # 2026-12-14: owns no website
        }
        tree = ast.parse((ROOT / 'app.py').read_text())
        node = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'staff_impact')
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'app.py', 'exec'), env)
        self.impact = env['staff_impact']


    async def test_blocked(self):
        self.ISS.rows = [{'id': 7}]
        code, j = await self.impact('t1', 'admin', 'zoe@t1.test', 'ins-t1')
        self.assertFalse(any('credit' in x['label'] for x in j['lose']))
        self.assertTrue(any('leaves the office' in x['label'] for x in j['lose']) and any('AGENT.md' in x['label'] for x in j['lose']))  # the checklist names the agent and its files too
        self.assertEqual(j['blocked'], 'reassign its active missions first: #7')

if __name__ == '__main__':
    unittest.main()
