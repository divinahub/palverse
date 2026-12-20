"""The desktop agent's settings page (127.0.0.1, token): state, settings, folders, pause, pairing errors; nothing reaches
Palverse and the real settings are untouched (a temporary home folder, a spare port). Run: python3 desktop-agent/test_ui.py"""
import json, os, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

HOME = tempfile.TemporaryDirectory(); os.environ['HOME'] = os.environ['USERPROFILE'] = os.environ['APPDATA'] = HOME.name
sys.path.insert(0, str(Path(__file__).parent))
import palverse_agent as P

P.UI_PORT = 47999
c = P.load(); c.update(token='pvd_test', name='Test Mac', server='http://127.0.0.1:9'); P.save(c)
P.serve_ui(); time.sleep(0.3)
tok = P.load()['ui_token']


def get(path, t=tok, host=None):
    h = {'X-Token': t, **({'Host': host} if host else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{P.UI_PORT}{path}', headers=h), timeout=5) as r: return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, e.read()


def post(o, t=tok):
    r = urllib.request.Request(f'http://127.0.0.1:{P.UI_PORT}/api/action', data=json.dumps(o).encode(), headers={'X-Token': t, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=5) as x: return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())


assert str(P.CONF).startswith(HOME.name)
assert get('/api/state', 'wrong')[0] == 403 and get('/api/state', tok, 'evil.example')[0] == 403   # the token, and this computer only
st = json.loads(get('/api/state')[1])
assert st['paired'] and st['name'] == 'Test Mac' and st['mode'] == 'ask' and st['version'] == P.VERSION
code, page = get('/?t=' + tok); assert code == 200 and b'Palverse Agent' in page
assert post({'action': 'mode', 'mode': 'auto'})[0] == 200 and P.load()['mode'] == 'auto'
# notifications of what agents do: on by default; off silences notify() (the Windows tray reads 'notify' from the state)
assert json.loads(get('/api/state')[1])['notify'] is True and b'Show notifications of what agents do' in get('/')[1]
sent = []; P.MAC, mac = True, P.MAC; P.osa, osa = (lambda cmd: sent.append(cmd)), P.osa
assert post({'action': 'notifications', 'enabled': False})[0] == 200 and json.loads(get('/api/state')[1])['notify'] is False
P.notify('Soul: ls'); assert sent == []
assert post({'action': 'notifications', 'enabled': True})[0] == 200; P.notify('Soul: ls'); assert len(sent) == 1 and 'Soul: ls' in sent[0]
P.MAC, P.osa = mac, osa
assert post({'action': 'session', 'minutes': 30})[0] == 200 and P.load()['session_min'] == 30
assert post({'action': 'add_folder', 'path': Path(HOME.name).anchor})[0] == 400                                       # not the whole disk
assert post({'action': 'add_folder', 'path': HOME.name + '/Docs'})[0] == 200 and len(P.load()['folders']) == 2
assert post({'action': 'pause'})[0] == 200 and P.STATE['paused'] and json.loads(get('/api/state')[1])['paused']
assert post({'action': 'pair', 'code': 'ABCD2345'})[0] == 400                                      # Palverse unreachable: a clear error
assert post({'action': 'nope'})[0] == 400 and post({'action': 'mode', 'mode': 'auto'}, 'bad')[0] == 403
assert post({'action': 'unpair'})[0] == 200 and not json.loads(get('/api/state')[1])['paired']
print('settings page ok')
HOME.cleanup()
