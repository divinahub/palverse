"""Exercise production ingest/tracking functions with an isolated in-memory database."""
import ast, asyncio, copy, importlib.util, json, types, unittest
from pathlib import Path
from unittest.mock import AsyncMock
ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location('staff_status', ROOT / 'staff_status.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

class DuplicateKeyError(Exception): pass
class Store:
    def __init__(self, unique=False): self.rows = []; self.unique = unique
    def matches(self, row, query): return all(row.get(k) == v for k, v in query.items())
    async def find_one(self, query): return copy.deepcopy(next((r for r in self.rows if self.matches(r, query)), None))
    async def insert_one(self, row):
        key = {k:row[k] for k in ('tenant_id','bot','task_id','attempt_id')} if self.unique and 'task_id' in row else None
        if key and any(self.matches(r,key) for r in self.rows): raise DuplicateKeyError()
        self.rows.append(copy.deepcopy(row))
    async def update_one(self, query, update, upsert=False):
        row = next((r for r in self.rows if self.matches(r, query)), None)
        if row is None and upsert:
            row = {**query, **update.get('$setOnInsert', {})}; self.rows.append(row)
        if row is None: return types.SimpleNamespace(modified_count=0)
        row.update(update.get('$set', {})); return types.SimpleNamespace(modified_count=1)

class ExecutionTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tasks, self.events, self.conn = Store(True), Store(), Store()
        self.clock = 1_000_000; self.seq = 0
        async def next_id(): self.seq += 1; return self.seq
        self.au = ('bot','agent','tenant')
        async def auth(req): return self.au
        async def body(req): return req.body
        self.env = {'asyncio': asyncio, 'secrets': __import__('secrets'), 'DuplicateKeyError': DuplicateKeyError,
          'transition':m.transition,'summarize':m.summarize,'task_fields':m.task_fields,
          'db':types.SimpleNamespace(staff_tasks=self.tasks), 'CONN':self.conn,'EV':self.events,
          'now_ms':lambda:self.clock,'next_id':next_id, 'broadcast':lambda *a:None,'activity':AsyncMock(return_value={}),
          'token_auth':auth,'rate_ok':lambda *a:True,'rl_key':lambda r:'key','jbody':body,
          'BOT_IDS':['agent','foreign'],'BOT_T':{'agent':'tenant','foreign':'other'},
          'TYPES':['task_started','task_done','task_progress','task_waiting','task_queued','task_failed','heartbeat','message','alert','idle'],
          'parse_ts':lambda t:t,'J':lambda code,body:(code,body), 'note_client':AsyncMock(),'Request':object, 'TRUSTED_PROXIES':1}
        tree=ast.parse((ROOT/'app.py').read_text())
        for name in ['client_ip','execution_event','execution_report','tracked_insight','handle']:
            node=next(n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
            node.decorator_list=[]; exec(compile(ast.Module(body=[node],type_ignores=[]),'app.py','exec'),self.env)
    async def post(self, **body):
        req=types.SimpleNamespace(url=types.SimpleNamespace(path='/api/events'),method='POST',headers={},client=None,body=body)
        return await self.env['handle'](req,'api/events')
    async def test_actual_ingest_and_heartbeat_does_not_pollute_feed(self):
        self.assertEqual((await self.post(type='task_started',task_id='t',attempt_id='1',text='Working'))[0],201)
        self.clock += 25_000
        self.assertEqual((await self.post(type='heartbeat',task_id='t',attempt_id='1'))[0],201)
        self.assertEqual(len(self.events.rows),1)
        await self.post(type='message',text='Chat update')
        self.assertEqual(m.summarize(self.conn.rows[0],self.tasks.rows,self.clock)['state'],'working')
        await self.post(type='idle')
        self.assertEqual(m.summarize(self.conn.rows[0],self.tasks.rows,self.clock)['state'],'working')
        await self.post(type='task_done',task_id='t',attempt_id='1')
        await self.post(type='task_started',task_id='t',attempt_id='1')
        self.assertEqual(self.tasks.rows[0]['state'],'done')
    async def test_reject_cross_bot_and_invalid_tracking(self):
        self.assertEqual((await self.post(bot='foreign',type='task_started'))[0],403)
        self.assertEqual((await self.post(type='task_progress'))[0],400)
        self.assertEqual((await self.post(type='task_started',task_id='x'))[0],400)
        self.assertEqual(len(self.tasks.rows),0)
    async def test_legacy_start_cannot_leave_a_previous_idle_claim(self):
        await self.post(type='idle')
        self.clock += 1
        await self.post(type='task_started',text='Legacy task')
        self.assertEqual(m.summarize(self.conn.rows[0],self.tasks.rows,self.clock)['state'],'unknown')
        self.clock += 1
        await self.post(type='idle')
        self.assertEqual(m.summarize(self.conn.rows[0],self.tasks.rows,self.clock)['state'],'idle')

    async def test_failed_attempt_and_retry(self):
        await self.post(type='task_started',task_id='t',attempt_id='1')
        await self.post(type='task_failed',task_id='t',attempt_id='1')
        self.clock += 1
        await self.post(type='task_started',task_id='t',attempt_id='2')
        self.assertEqual(m.summarize(self.conn.rows[0],self.tasks.rows,self.clock)['state'],'working')
        await self.post(type='task_done',task_id='t',attempt_id='2')
        self.assertEqual(m.summarize(self.conn.rows[0],self.tasks.rows,self.clock)['state'],'idle')
    async def test_concurrent_progress_and_completion(self):
        await self.post(type='task_started',task_id='t',attempt_id='1')
        self.clock += 1
        await asyncio.gather(self.post(type='task_progress',task_id='t',attempt_id='1'),
                             self.post(type='task_done',task_id='t',attempt_id='1'))
        self.assertEqual(len(self.tasks.rows),1)
        self.assertEqual(self.tasks.rows[0]['state'],'done')

    async def test_iris_whole_operation_and_failure(self):
        @self.env['tracked_insight']('Analyzing signals')
        async def operation(T,hire):
            self.assertEqual(self.tasks.rows[-1]['state'],'working')
            return False
        await operation('tenant',{'bot':'agent'})
        self.assertEqual(self.tasks.rows[-1]['state'],'failed')
        @self.env['tracked_insight']('Collecting signals')
        async def broken(T,hire): raise RuntimeError('service down')
        with self.assertRaises(RuntimeError): await broken('tenant',{'bot':'agent'})
        self.assertEqual(self.tasks.rows[-1]['state'],'failed')

if __name__ == '__main__': unittest.main()

