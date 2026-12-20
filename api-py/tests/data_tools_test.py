"""Airtable and Supabase for agents (data_tools.py): connecting checks the key, the agent routes call the service with the
workspace's key, Airtable writes go 10 records at a time, Supabase refuses update/delete without a filter and caps rows,
a refused key becomes "reconnect". A fake Airtable and Supabase, in-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/data_tools_test.py"""
import base64, json, os, sys, types, unittest, urllib.parse; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import data_tools as DT

PAT = 'patABCDEFGHIJ12345.' + 'a' * 64
BASE = 'app' + 'A' * 14
JWT = lambda role: 'eyJhbGciOiJIUzI1NiJ9.' + base64.urlsafe_b64encode(json.dumps({'role': role}).encode()).decode().rstrip('=') + '.sig'


class Resp:
    def __init__(s, code, body): s.status_code, s.body = code, json.dumps(body).encode()


class Req:
    def __init__(s, query=None, data=None): s.query_params, s.data = query or {}, data


def app():
    async def jbody(req, lim=0): return req.data
    return types.SimpleNamespace(db=AsyncMongoMockClient()['t'], enc_key=lambda v: 'E:' + v, dec_key=lambda v: v[2:], J=Resp, jbody=jbody)


class DataToolsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls, self.old = [], DT.http
        def http(method, url, headers, body=None, who=''):
            self.calls.append((method, url, headers, body))
            if 'bad' in json.dumps(headers): raise DT.DataError(401, f'{who} answered 401: invalid')
            if url.endswith('/meta/whoami'): return 200, {'id': 'usr1', 'email': 'ann@acme.io'}
            if url.endswith('/meta/bases'): return 200, {'bases': [{'id': BASE, 'name': 'CRM', 'permissionLevel': 'create', 'x': 1}]}
            if '/rest/v1/' in url and url.endswith('/rest/v1/'): return 200, {'definitions': {'orders': {'properties': {'id': {'format': 'bigint'}, 'status': {'format': 'text'}}}}}
            if method in ('POST', 'PATCH') and 'airtable' in url: return 200, {'records': [{'id': 'rec' + 'B' * 14, **r} for r in body['records']]}
            if method == 'DELETE' and 'airtable' in url: return 200, {'records': [{'id': x, 'deleted': True} for x in urllib.parse.parse_qs(urllib.parse.urlparse(url).query)['records[]']]}
            return 200, [{'id': 1, 'status': 'open'}] if '/rest/v1/' in url else {'records': []}
        DT.http = http

    def tearDown(self): DT.http = self.old

    async def test_connect_checks_keys(self):
        A = app()
        with self.assertRaises(DT.DataError): await DT.connect(A, 'acme', 'airtable', {'key': 'keyOld123'}, 'o@x')  # old API keys are gone
        self.assertIn('ann@acme.io', await DT.connect(A, 'acme', 'airtable', {'key': PAT}, 'o@x'))
        with self.assertRaises(DT.DataError): await DT.connect(A, 'acme', 'supabase', {'url': 'http://x.supabase.co', 'key': JWT('anon')}, 'o@x')
        note = await DT.connect(A, 'acme', 'supabase', {'url': 'https://abcdefghijklm.supabase.co/', 'key': JWT('service_role')}, 'o@x')
        self.assertIn('bypasses Row Level Security', note)
        d = await DT.acc(A).find_one({'tool': 'supabase'})
        self.assertEqual((d['url'], d['kind'], d['tables']), ('https://abcdefghijklm.supabase.co', 'secret', 1))
        st = await DT.status(A, 'acme')
        self.assertEqual((st['airtable']['state'], st['supabase']['state']), ('connected', 'connected'))
        self.assertEqual([DT.key_kind(k) for k in (JWT('anon'), 'sb_secret_abcdefghijk', 'sb_publishable_abcdefghijk')], ['public', 'secret', 'public'])
        sbh = self.calls[-1][2]; self.assertEqual(sbh['apikey'], JWT('service_role')); self.assertTrue(sbh['Authorization'].startswith('Bearer '))
        self.assertNotIn('Authorization', DT.sb_h('sb_secret_abcdefghijk'))  # new-style keys go in apikey only

    async def test_airtable_routes(self):
        A = app(); await DT.connect(A, 'acme', 'airtable', {'key': PAT}, 'o@x')
        call = lambda p, m='GET', q=None, o=None: DT.agent_api(A, Req(q, o), '/api/airtable' + p, m, 'acme', 'airtable')
        r = await call('/bases'); self.assertEqual(json.loads(r.body)['bases'], [{'id': BASE, 'name': 'CRM', 'permissionLevel': 'create'}])
        self.assertEqual(self.calls[-1][2]['Authorization'], 'Bearer ' + PAT)
        await call(f'/bases/{BASE}/Leads%20Q3', q={'formula': "{Status}='Open'", 'fields': 'Name,Status', 'sort': '-Created', 'max': '5'})
        url = self.calls[-1][1]; qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertIn('/Leads%20Q3?', url); self.assertEqual(qs['filterByFormula'], ["{Status}='Open'"]); self.assertEqual(qs['sort[0][direction]'], ['desc']); self.assertEqual(qs['pageSize'], ['5'])
        n = len(self.calls)
        r = await call(f'/bases/{BASE}/Leads', 'POST', o={'records': [{'fields': {'Name': str(i)}} for i in range(23)]})
        self.assertEqual(r.status_code, 201); self.assertEqual(len(self.calls) - n, 3)  # 10 + 10 + 3
        self.assertEqual((await call(f'/bases/{BASE}/Leads', 'PATCH', o={'records': [{'fields': {'Name': 'x'}}]})).status_code, 400)  # id needed
        r = await call(f'/bases/{BASE}/Leads', 'DELETE', q={'ids': ','.join('rec' + c * 14 for c in 'CDE')})
        self.assertEqual(len(json.loads(r.body)['deleted']), 3)
        self.assertEqual((await call(f'/bases/{BASE}/Leads', 'DELETE', q={'ids': 'all'})).status_code, 400)
        self.assertEqual((await call('/bases/notabase/Leads')).status_code, 400)

    async def test_airtable_schema(self):
        A = app(); await DT.connect(A, 'acme', 'airtable', {'key': PAT}, 'o@x')
        old = DT.http
        def http(method, url, headers, body=None, who=''):
            if url.endswith(f'/meta/bases/{BASE}/tables') and method == 'GET':
                self.calls.append((method, url, headers, body))
                return 200, {'tables': [{'id': 'tbl' + 'C' * 14, 'name': 'Customers', 'fields': [{'id': 'fld1', 'name': 'Name', 'type': 'singleLineText'}]}]}
            if '/fields' in url:
                self.calls.append((method, url, headers, body)); return 200, {'id': 'fldN', **body}
            if url.endswith('/tables') and method == 'POST':
                self.calls.append((method, url, headers, body)); return 200, {'id': 'tblN', **body}
            return old(method, url, headers, body, who)
        DT.http = http
        call = lambda p, m, o: DT.agent_api(A, Req(None, o), f'/api/airtable/bases/{BASE}/schema' + p, m, 'acme', 'airtable')
        r = await call('/fields', 'POST', {'table': 'Customers', 'fields': [{'name': 'Name', 'type': 'singleLineText'}, {'name': 'Fee (USD)', 'type': 'currency'},
                                                                           {'name': 'Status', 'type': 'singleSelect', 'options': {'choices': [{'name': 'New'}]}}]})
        d = json.loads(r.body); self.assertEqual(r.status_code, 201); self.assertEqual(d['already_there'], ['Name'])
        self.assertEqual([f['name'] for f in d['added']], ['Fee (USD)', 'Status'])
        posts = [c for c in self.calls if c[0] == 'POST']
        self.assertTrue(posts[-2][1].endswith(f"/tables/tbl{'C' * 14}/fields")); self.assertEqual(posts[-2][3]['options'], {'precision': 2, 'symbol': '$'})
        self.assertEqual(posts[-1][3]['options'], {'choices': [{'name': 'New'}]})
        self.assertEqual((await call('/fields', 'POST', {'table': 'Nope', 'fields': [{'name': 'x', 'type': 'email'}]})).status_code, 404)
        self.assertEqual((await call('/fields', 'POST', {'table': 'Customers', 'fields': [{'name': 'x', 'type': 'bad type!'}]})).status_code, 400)
        r = await call('/tables', 'POST', {'name': 'Leads', 'fields': [{'name': 'Name', 'type': 'singleLineText'}, {'name': 'When', 'type': 'date'}]})
        self.assertEqual(r.status_code, 201); self.assertEqual(self.calls[-1][3]['fields'][1]['options'], {'dateFormat': {'name': 'iso'}})
        r = await call('/fields', 'PATCH', {'table': 'Customers', 'field': 'Name', 'name': 'Full name'})
        self.assertEqual(r.status_code, 200); self.assertTrue(self.calls[-1][1].endswith('/fields/fld1')); self.assertEqual(self.calls[-1][3], {'name': 'Full name'})

    async def test_supabase_routes_and_guards(self):
        A = app(); await DT.connect(A, 'acme', 'supabase', {'url': 'https://abcdefghijklm.supabase.co', 'key': JWT('anon')}, 'o@x')
        call = lambda p, m='GET', q=None, o=None: DT.agent_api(A, Req(q, o), '/api/supabase' + p, m, 'acme', 'supabase')
        r = await call('/tables'); self.assertEqual(json.loads(r.body)['tables'][0]['table'], 'orders')
        await call('/tables/orders', q={'query': 'status=eq.open&order=created_at.desc&limit=5000'})
        self.assertIn('/rest/v1/orders?status=eq.open&order=created_at.desc&limit=1000', self.calls[-1][1])  # capped
        for m in ('PATCH', 'DELETE'):
            r = await call('/tables/orders', m, q={'query': 'order=id.desc'}, o={'values': {'status': 'x'}})
            self.assertEqual(r.status_code, 400); self.assertIn('needs a filter', json.loads(r.body)['error'])
        r = await call('/tables/orders', 'PATCH', q={'query': 'id=eq.42'}, o={'values': {'status': 'done'}})
        self.assertEqual(r.status_code, 200); self.assertEqual(self.calls[-1][2]['Prefer'], 'return=representation')
        self.assertEqual((await call('/tables/orders;drop')).status_code, 404)
        self.assertEqual((await call('/tables/orders', q={'query': 'id=eq.1;select pg_sleep(9)'})).status_code, 400)
        r = await call('/tables/orders', 'POST', o={'rows': [{'status': 'new'}]}); self.assertEqual(r.status_code, 201)
        r = await call('/rpc/total_sales', 'POST', o={'args': {'month': 12}}); self.assertEqual(self.calls[-1][3], {'month': 12})
        self.assertEqual(json.loads((await call('')).body)['key'], 'public (RLS applies)')

    async def test_not_connected_and_refused_key(self):
        A = app()
        r = await DT.agent_api(A, Req(), '/api/airtable/bases', 'GET', 'acme', 'airtable')
        self.assertEqual(r.status_code, 409); self.assertIn('Connectors → Airtable', json.loads(r.body)['error'])
        await DT.acc(A).insert_one({'tenant_id': 'acme', 'tool': 'airtable', 'key_enc': 'E:badkey'})
        r = await DT.agent_api(A, Req(), '/api/airtable/bases', 'GET', 'acme', 'airtable')
        self.assertEqual(r.status_code, 409); self.assertIn('reconnects', json.loads(r.body)['error'])


if __name__ == '__main__':
    unittest.main()
