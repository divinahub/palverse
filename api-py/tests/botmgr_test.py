"""Owner permission and tenant isolation for bot managers (PUT /api/botmgr). Uses the real chat_api."""
import ast, asyncio, copy, types, unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]

class Coll:
    def __init__(self): self.rows = []
    def matches(self, row, query):
        for k, v in query.items():
            if isinstance(v, dict) and '$in' in v:
                if row.get(k) not in v['$in']: return False
            elif row.get(k) != v: return False
        return True
    def find(self, query, proj=None):
        rows = [copy.deepcopy(r) for r in self.rows if self.matches(r, query)]
        if proj:
            drop = {k for k, v in proj.items() if v == 0}
            rows = [{k: v for k, v in r.items() if k not in drop} for r in rows]
        async def gen():
            for r in rows: yield r
        return gen()
    async def find_one(self, query):
        return copy.deepcopy(next((r for r in self.rows if self.matches(r, query)), None))
    async def update_one(self, query, update, upsert=False):
        row = next((r for r in self.rows if self.matches(r, query)), None)
        if row is None:
            if not upsert: return types.SimpleNamespace(modified_count=0)
            row = dict(query); self.rows.append(row)
        row.update(copy.deepcopy(update.get('$set', {})))
        return types.SimpleNamespace(modified_count=1)

class BotMgrTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mem, self.bmg, self.clients = Coll(), Coll(), Coll()
        self.mem.rows = [
            {'tenant_id': 't1', 'email': 'ada@t1.test', 'role': 'owner', 'status': 'active'},
            {'tenant_id': 't1', 'email': 'bob@t1.test', 'role': 'member', 'status': 'active'},
            {'tenant_id': 't1', 'email': 'cam@t1.test', 'role': 'admin', 'status': 'active'},
            {'tenant_id': 't1', 'email': 'ivy@t1.test', 'role': 'member', 'status': 'invited'},
            {'tenant_id': 't1', 'email': 'old@t1.test', 'role': 'member', 'status': 'removed'},
            {'tenant_id': 't2', 'email': 'zoe@t2.test', 'role': 'owner', 'status': 'active'},
        ]
        self.bmg.rows = [
            {'tenant_id': 't1', 'bot': 'alpha', 'manager_email': 'bob@t1.test', 'note': 'keep-me'},
            {'tenant_id': 't2', 'bot': 'beta', 'manager_email': 'zoe@t2.test', 'note': 'other-tenant'},
        ]
        self.clients.rows = [{'bot': 'alpha', 'client': 'desk', 'ua': 'ua', 'ip': '1.1.1.1', 'ts': 1, 'tenant_id': 't1'}]
        bots = {'t1': ['alpha', 'wren'], 't2': ['beta']}
        env = {
            'asyncio': asyncio, 'MEM': self.mem, 'BMG': self.bmg,
            'db': types.SimpleNamespace(bot_clients=self.clients),
            'tids': lambda T: list(bots.get(T, [])),
            'J': lambda code, body: (code, body),
            'jbody': lambda req, n=None: _body(req),
            '_s': lambda v, n: str(v).strip()[:n] if v is not None else '',
            'now_ms': lambda: 5000,
            'actor_of': lambda who: who[1] or 'master',
            'push_presence': lambda T: _noop(),
        }
        tree = ast.parse((ROOT / 'app.py').read_text())
        for name in ('managers', 'chat_api'):
            node = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
            exec(compile(ast.Module(body=[node], type_ignores=[]), 'app.py', 'exec'), env)
        self.api = env['chat_api']

    def _who(self, email, tenant, role):
        return ('owner', email, tenant), role

    async def put(self, email, tenant, role, bot, body):
        req = types.SimpleNamespace(body=body)
        return await self.api(req, f'/api/botmgr/{bot}', 'PUT', ('owner', email, tenant), role)

    async def get(self, email, tenant, role):
        return await self.api(types.SimpleNamespace(body=None), '/api/botmgr', 'GET', ('owner', email, tenant), role)

    async def test_only_workspace_owner_can_assign_and_clear(self):
        code, body = await self.put('bob@t1.test', 't1', 'member', 'alpha', {'email': 'ivy@t1.test'})
        self.assertEqual(code, 403)
        code, body = await self.put('cam@t1.test', 't1', 'admin', 'alpha', {'email': 'ivy@t1.test'})
        self.assertEqual(code, 403)
        code, body = await self.api(types.SimpleNamespace(body={'email': 'ivy@t1.test'}), '/api/botmgr/alpha', 'PUT', ('bot', 'alpha', 't1'), None)
        self.assertEqual(code, 403)
        self.assertEqual(self._row('t1', 'alpha')['manager_email'], 'bob@t1.test')
        code, body = await self.put('ada@t1.test', 't1', 'owner', 'alpha', {'email': 'Ivy@T1.test'})
        self.assertEqual((code, body['manager_email']), (200, 'ivy@t1.test'))
        saved = self._row('t1', 'alpha')
        self.assertEqual(saved['manager_email'], 'ivy@t1.test')
        self.assertEqual(saved['note'], 'keep-me')  # assignment does not delete other fields
        self.assertEqual(saved['by'], 'ada@t1.test')
        code, body = await self.put('ada@t1.test', 't1', 'owner', 'alpha', {'email': ''})
        self.assertEqual(body['manager_email'], '')
        self.assertEqual(self._row('t1', 'alpha')['manager_email'], '')
        self.assertEqual(self._row('t1', 'alpha')['note'], 'keep-me')

    async def test_tenant_isolation(self):
        code, body = await self.put('ada@t1.test', 't1', 'owner', 'beta', {'email': 'bob@t1.test'})
        self.assertEqual(code, 404)
        self.assertEqual(self._row('t2', 'beta')['manager_email'], 'zoe@t2.test')
        code, body = await self.put('ada@t1.test', 't1', 'owner', 'alpha', {'email': 'zoe@t2.test'})
        self.assertEqual(code, 400)
        self.assertEqual(self._row('t1', 'alpha')['manager_email'], 'bob@t1.test')
        code, body = await self.put('ada@t1.test', 't1', 'owner', 'wren', {'email': 'old@t1.test'})
        self.assertEqual(code, 400)  # removed members are not assignable
        code, body = await self.put('ada@t1.test', 't1', 'owner', 'wren', {'email': 'ivy@t1.test'})
        self.assertEqual(code, 200)
        code, body = await self.get('bob@t1.test', 't1', 'member')
        self.assertEqual(code, 200)
        self.assertEqual(set(body['managers']), {'alpha', 'wren'})
        self.assertNotIn('beta', body['managers'])
        self.assertNotIn('clients', body)
        code, body = await self.get('ada@t1.test', 't1', 'owner')
        self.assertEqual(body['managers']['wren'], 'ivy@t1.test')
        self.assertEqual(body['managers']['alpha'], 'bob@t1.test')
        self.assertEqual(body['clients']['alpha']['client'], 'desk')
        self.assertEqual(self._row('t2', 'beta')['note'], 'other-tenant')

    def _row(self, tenant, bot):
        return next(r for r in self.bmg.rows if r['tenant_id'] == tenant and r['bot'] == bot)

async def _body(req):
    return req.body

async def _noop():
    return None

if __name__ == '__main__':
    unittest.main()
