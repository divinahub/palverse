"""Proxies for remote Chrome (remote_agents.py parse_proxy, ProxyRelay, chrome_new): the agent picks a proxy, Chrome reaches it
through a relay on this host that adds the login, and only the Grid server may use that relay. Local sockets only."""
import asyncio, base64, json, sys, tempfile, unittest, unittest.mock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import remote_agents as RA


class Request:
    method = 'POST'
    def __init__(self, data): self.data = data
    async def body(self): return json.dumps(self.data).encode()


def data(resp): return json.loads(resp.body) if hasattr(resp, 'body') else resp


class Parse(unittest.TestCase):
    def test_the_forms_people_paste(self):
        want = {'host': '93.184.216.34', 'port': 8080, 'user': 'knym', 'password': 'p1:3x'}
        self.assertEqual(RA.parse_proxy('93.184.216.34:8080:knym:p1:3x'), want)
        self.assertEqual(RA.parse_proxy('knym:p1:3x@93.184.216.34:8080'), want)
        self.assertEqual(RA.parse_proxy(' http://knym:p1:3x@93.184.216.34:8080/ '), want)
        self.assertEqual(RA.parse_proxy('proxy.example.com:8080'), {'host': 'proxy.example.com', 'port': 8080, 'user': None, 'password': None})
        for bad in ('', '93.184.216.34', '93.184.216.34:0', '93.184.216.34:x', 'a:1:user', 'socks5://h:1', 'h:1:u:p w', 'bad_host!:1', 'h:99999', None):
            with self.assertRaises(ValueError, msg=bad): RA.parse_proxy(bad)

    def test_only_public_proxies(self):
        for host in ('127.0.0.1', '10.0.0.5', '192.168.1.1', '169.254.169.254', 'localhost'):
            with self.assertRaises(ValueError, msg=host): RA.public_address(host, 80)
        self.assertEqual(RA.public_address('8.8.8.8', 80), '8.8.8.8')


class Upstream:
    """A fake HTTP proxy with a login: answers CONNECT (then echoes) and plain GETs; remembers what it was sent."""
    def __init__(self): self.heads = []
    async def handle(self, r, w):
        head = await r.readuntil(b'\r\n\r\n'); self.heads.append(head)
        if b'Proxy-Authorization: Basic ' + base64.b64encode(b'knym:secret') not in head:
            w.write(b'HTTP/1.1 407 Proxy Authentication Required\r\n\r\n'); await w.drain(); w.close(); return
        if head.startswith(b'CONNECT '):
            w.write(b'HTTP/1.1 200 Connection established\r\n\r\n'); await w.drain()
            while chunk := await r.read(1024): w.write(b'echo:' + chunk); await w.drain()
        else: w.write(b'HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello'); await w.drain()
        w.close()


class Relay(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.up = Upstream(); self.server = await asyncio.start_server(self.up.handle, '127.0.0.1', 0)
        self.up_port = self.server.sockets[0].getsockname()[1]
        self.proxy = {'host': 'proxy.example.com', 'port': self.up_port, 'user': 'knym', 'password': 'secret'}

    async def asyncTearDown(self): self.server.close()

    async def relay(self, allowed=('127.0.0.1',)):
        r = RA.ProxyRelay(self.proxy, '127.0.0.1', allowed); await r.start('127.0.0.1', '18150-18199'); return r

    async def test_connect_tunnels_carry_the_login_chrome_cannot_send(self):
        r = await self.relay()
        try:
            rd, wr = await asyncio.open_connection('127.0.0.1', r.port)
            wr.write(b'CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\nProxy-Connection: keep-alive\r\n\r\n'); await wr.drain()
            self.assertEqual(await rd.readuntil(b'\r\n\r\n'), b'HTTP/1.1 200 Connection established\r\n\r\n')
            wr.write(b'tls bytes'); await wr.drain()
            self.assertEqual(await rd.read(100), b'echo:tls bytes')
            head = self.up.heads[-1]
            self.assertTrue(head.startswith(b'CONNECT example.com:443 HTTP/1.1\r\n')); self.assertNotIn(b'Proxy-Connection', head)
            wr.close()
            rd, wr = await asyncio.open_connection('127.0.0.1', r.port)  # plain http: one request per connection, with the login
            wr.write(b'GET http://example.com/ HTTP/1.1\r\nHost: example.com\r\nConnection: keep-alive\r\n\r\n'); await wr.drain()
            self.assertTrue((await rd.read()).endswith(b'hello'))
            self.assertIn(b'Connection: close\r\n', self.up.heads[-1]); self.assertNotIn(b'keep-alive', self.up.heads[-1])
        finally: await r.stop()

    async def test_only_the_grid_server_may_use_it(self):
        r = await self.relay(allowed=('203.0.113.7',))
        try:
            rd, wr = await asyncio.open_connection('127.0.0.1', r.port)
            wr.write(b'CONNECT example.com:443 HTTP/1.1\r\n\r\n'); await wr.drain()
            try: got = await rd.read()
            except OSError: got = b''  # Windows reports the close as a reset
            self.assertEqual(got, b''); self.assertEqual(self.up.heads, [])  # closed, nothing passed on
        finally: await r.stop()

    async def test_ports_in_use_are_skipped_and_a_full_range_refused(self):
        a = await self.relay(); b = RA.ProxyRelay(self.proxy, '127.0.0.1', ['127.0.0.1'])
        try:
            await b.start('127.0.0.1', f'{a.port}-{a.port + 5}', {a.port}); self.assertNotEqual(a.port, b.port)
            with self.assertRaises(RA.GridError): await RA.ProxyRelay(self.proxy, '127.0.0.1', []).start('127.0.0.1', f'{a.port}-{a.port}', {a.port})
        finally: await a.stop(); await b.stop()


class FakeGrid:
    def __init__(self): self.live, self.started = {}, []
    def sessions(self): return {'ready': True, 'free': 2 - len(self.live), 'total': 2, 'sessions': [{'id': k} for k in self.live]}
    def new(self, profile=None, proxy=None):
        sid = f'{len(self.started) + 1:032x}'; self.live[sid] = proxy; self.started.append((profile, proxy)); return sid
    def close(self, sid): self.live.pop(sid, None)
    def conf(self): return 'http://203.0.113.7:4444', 'Basic x'


class ChromeWithProxy(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(); Path(self.tmp.name, 'data').mkdir()
        import mongomock
        self.grid = FakeGrid(); self.svc = RA.RemoteAgents(self.tmp.name, grid=self.grid, claude_bin=sys.executable, db=mongomock.MongoClient()['p'])
        patches = [unittest.mock.patch.object(RA, 'PROXY_RELAY_HOST', '127.0.0.1'), unittest.mock.patch.object(RA, 'PROXY_PORTS', '18150-18199'),
                   unittest.mock.patch.object(RA, 'public_address', lambda host, port: '127.0.0.1')]
        for p in patches: p.start(); self.addCleanup(p.stop)

    async def asyncTearDown(self): await self.svc.stop(); self.tmp.cleanup()

    async def new(self, **kw):
        return data(await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'max', 'profile': 'pv_x', **kw}), owner='acme'))

    async def test_the_agent_chooses_the_proxy_per_instance(self):
        a = await self.new(proxy='93.184.216.34:8080:knym:secret')
        self.assertEqual(a['proxy'], '93.184.216.34:8080')  # never the login
        relay = self.svc.relays[a['id']]
        self.assertEqual(self.grid.started[-1], ('pv_x', f'127.0.0.1:{relay.port}'))  # Chrome gets the relay, not the proxy or its login
        self.assertEqual(relay.allowed, {'203.0.113.7'})  # only the Grid server
        self.assertNotIn('secret', json.dumps(self.svc.chrome.find_one({'_id': a['id']}), default=str))
        same = await self.new(); self.assertEqual((same['id'], same['reused'], same['proxy']), (a['id'], True, '93.184.216.34:8080'))
        again = await self.new(proxy='93.184.216.34:8080:knym:secret'); self.assertTrue(again['reused'])
        other = await self.new(proxy='93.184.216.35:7000:knym:secret')  # another proxy: a new instance, the old one and its relay gone
        self.assertNotEqual(other['id'], a['id']); self.assertNotIn(a['id'], self.grid.live); self.assertNotIn(a['id'], self.svc.relays)
        direct = await self.new(proxy='')
        self.assertEqual((direct.get('proxy'), self.grid.started[-1][1]), (None, None)); self.assertEqual(self.svc.relays, {})
        self.assertEqual((await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'max', 'proxy': 'nonsense'}), owner='acme')).status_code, 400)

    async def test_closing_or_the_grid_timing_out_ends_its_relay(self):
        a = await self.new(proxy='93.184.216.34:8080:knym:secret')
        data(await self.svc.chrome_close(a['id'], owner='acme')); self.assertEqual(self.svc.relays, {})
        b = await self.new(proxy='93.184.216.34:8080:knym:secret'); self.grid.live.clear()  # the Grid's idle timeout
        await self.svc.chrome_live(); self.assertEqual(self.svc.relays, {})
        c = await self.new(proxy='93.184.216.34:8080:knym:secret')
        await self.svc.relays.pop(c['id']).stop()  # a service restart: its relay is gone, the Grid still has the instance
        fresh = await self.new()
        self.assertNotEqual(fresh['id'], c['id']); self.assertNotIn(c['id'], self.grid.live)  # not reused: it could not browse

    async def test_a_host_without_a_relay_address_refuses_proxies(self):
        with unittest.mock.patch.object(RA, 'PROXY_RELAY_HOST', ''):
            r = await self.svc.chrome_new(Request({'tenant': 'acme', 'agent': 'max', 'proxy': '93.184.216.34:8080'}), owner='acme')
        self.assertEqual(r.status_code, 503)


if __name__ == '__main__':
    unittest.main()
