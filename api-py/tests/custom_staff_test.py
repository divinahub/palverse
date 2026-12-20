"""Custom agents: only an owner or admin of this workspace can create one, and it stays in that workspace."""
import ast, unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]

class CustomStaffTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bots, self.blocked, self.limit = [], None, False
        env = {
            'J': lambda code, body: (code, body),
            'OWNER_EMAIL': 'captain@palverse.test',
            'BOT_T': {'taken': 'other'}, 'ARCH': {},
            're': __import__('re'), 'secrets': __import__('secrets'),
            '_s': lambda v, n: str(v).strip()[:n] if v is not None else '',
            'plan_block': self._plan, 'XB': self, 'MA': self, 'add_bot': self._add,
            'mint_key': self._key, 'setup_text': lambda b, T, key: f'{b["id"]}|{T}|{key}',
            'broadcast': lambda *a: None, 'activity': self._activity,
            'sys': __import__('sys'), '__name__': __name__,
            'TADM': __import__('types').SimpleNamespace(allowed=self._allowed),  # platform console
        }
        tree = ast.parse((ROOT / 'app.py').read_text())
        node = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'create_custom_agent')
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'app.py', 'exec'), env)
        self.create = env['create_custom_agent']

    async def _allowed(self, A, T, sec, key):
        self.assertEqual((sec, key), ('brains', 'custom_agents'))
        return not getattr(self, 'console_off', False)
    async def _plan(self, T, what):
        self.assertEqual(what, 'agents')
        return (402, {'error': 'limit', 'tenant': T}) if self.limit else None
    async def insert_one(self, doc): self.bots.append(doc)
    async def update_one(self, *a, **k): return None
    def _add(self, b): self.create.__globals__['BOT_T'][b['id']] = b['tenant']
    async def _key(self, bid):
        self.assertEqual(self.create.__globals__['BOT_T'][bid], self.bots[-1]['tenant'])
        return 'pvb_test'
    async def _activity(self, T, fresh=False): return {}

    async def test_member_cannot_create_and_limit_creates_nothing(self):
        code, body = await self.create('t1', 'member', 'bob@t1.test', 'Scout')
        self.assertEqual(code, 403)
        self.assertEqual(self.bots, [])
        self.console_off = True  # Palverse turned custom agents off for this workspace
        self.assertEqual((await self.create('t1', 'owner', 'ada@t1.test', 'Scout'))[0], 403)
        self.console_off = False
        self.limit = True
        code, body = await self.create('t1', 'owner', 'ada@t1.test', 'Scout')
        self.assertEqual((code, body['tenant']), (402, 't1'))
        self.assertEqual(self.bots, [])

    async def test_owner_creates_in_this_workspace_only(self):
        self.assertEqual((await self.create('t1', 'owner', 'ada@t1.test', 'A'))[0], 400)
        code, body = await self.create('t1', 'owner', 'ada@t1.test', 'Scout')
        self.assertEqual(code, 201)
        self.assertEqual(body['bot']['tenant'], 't1')
        self.assertTrue(body['bot']['custom'])
        self.assertEqual(body['key'], 'pvb_test')
        self.assertTrue(body['setup'].startswith(body['bot']['id'] + '|t1|pvb_test'))
        self.assertTrue(self.bots[-1]['custom'])
        self.assertNotIn('builtin', self.bots[-1])
        code, body = await self.create('t2', 'admin', 'zoe@t2.test', 'Scout')
        self.assertEqual(code, 201)
        self.assertEqual(body['bot']['tenant'], 't2')
        self.assertNotEqual(body['bot']['id'], self.bots[0]['id'])
        self.assertEqual(self.create.__globals__['BOT_T']['taken'], 'other')

if __name__ == '__main__':
    unittest.main()
