"""Exercise Swift URLSession cookies and the chat lifecycle without a real workspace."""
import json
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def handle_api(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or '{}')
        self.path, _, query = self.path.partition('?')
        login = self.path == '/api/auth/password'
        if self.path == SESSION:  # the chat's steps: a server from before this route refuses the app's token (it must not sign out)
            if self.server.legacy: return self.send_error(401)
            assert self.command == 'GET' and query.startswith('after=') and self.headers.get('Authorization') == 'Bearer pvchat_test', query
            after = int(query[6:])
            result = dict(events=STEPS[after:], next=len(STEPS))
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers()
            return self.wfile.write(json.dumps(result).encode())
        if login:
            assert body == dict(email='test@example.org', password='test', desktop='chat')
        elif self.server.legacy and 'pv_s=test' not in self.headers.get('Cookie', ''):
            return self.send_error(401)
        elif not self.server.legacy and self.headers.get('Authorization') != 'Bearer pvchat_test':
            return self.send_error(401)
        if self.path == '/api/agentchat/mia' and self.command == 'POST':
            assert body == {'text': 'Hello'}
        if self.path == '/api/wiring/mia/brain':
            assert self.command == 'PUT' and body == {'id':'brain_1'}
            self.server.assigned = True
        if self.path == '/api/wiring/_/brain-rotation':
            assert body == {'enabled':True, 'order':['brain_1']}
        team = dict(id='local', name='Example')
        result = {
            '/api/auth/password': {} if self.server.legacy else {'chat_token': 'pvchat_test'},
            '/api/auth/chat/logout': {},
            '/api/me': dict(email='test@example.org', tenant=team, tenants=[team]),
            '/api/agentchat': dict(agents=[dict(staff='mia', name='Mia', brain='Work' if self.server.assigned else None)]),
            '/api/wiring': dict(workspace='local', rotation=dict(enabled=False),
                                pool=[dict(id='brain_1', name='Work', type='codex', status='working', local=False, assigned_count=0)],
                                staff=[dict(staff='mia', wiring=dict(brain=None))]),
            '/api/wiring/mia/brain': {},
            '/api/wiring/_/brain-rotation': {},
            '/api/agentchat/mia': dict(log=[dict(r='user', by='Ada', t='Hello', ts=1000), dict(r='out', t='Hi', ts=1000)], busy=True,
                                       session='ra_0123456789ab'),
            '/api/agentchat/mia/stop': {},
        }[self.path]
        self.send_response(202 if self.command == 'POST' and self.path.startswith('/api/agentchat/') else 200)
        if self.path == '/api/auth/chat/logout': self.server.revoked = True
        if login and self.server.legacy:
            self.send_header('Set-Cookie', 'pv_s=test; Path=/; HttpOnly; SameSite=Lax')
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())

    do_GET = do_POST = do_PUT = handle_api


SESSION = '/api/sessions/claude/ra_0123456789ab'
STEPS = [dict(kind='prompt', turn=1, text='Hello', who='Ada', ts=1),
         dict(kind='tool', id='t1', name='Bash', desc='List files', input='ls'),
         dict(kind='tool_result', id='t1', error=False, text='a.txt'),
         dict(kind='thinking', text='private reasoning'),
         dict(kind='text', text='Hi'), dict(kind='result', error=False, text='Hi', ms=3000)]


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp, HTTPServer(('127.0.0.1', 0), Handler) as server:
        subprocess.run(['swiftc', 'ChatStore.swift', 'tests/ChatSmoke.swift', '-o', tmp + '/test'], check=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for server.legacy in (False, True):
            server.revoked = server.assigned = False
            subprocess.run([tmp + '/test', f'http://127.0.0.1:{server.server_port}'] + (['legacy'] if server.legacy else []), check=True, timeout=15)
            assert server.revoked != server.legacy
        server.shutdown()
