"""palverse-fb without Facebook: page parsing, auth, connect validation, cookie handling. Run: pytest -q fb/service/tests"""
import importlib, json, os, pathlib, sys
import pytest
from fastapi.testclient import TestClient

HERE = pathlib.Path(__file__).resolve().parent.parent

@pytest.fixture()
def fb(tmp_path, monkeypatch):
    (tmp_path / 'tok').write_text('tok')
    monkeypatch.setenv('FB_SESSIONS', str(tmp_path / 's')); monkeypatch.setenv('FB_TOKEN_FILE', str(tmp_path / 'tok'))
    sys.path.insert(0, str(HERE)); sys.modules.pop('app', None); mod = importlib.import_module('app')
    yield mod, tmp_path
    sys.path.remove(str(HERE))

def test_parse_groups(fb):
    mod, _ = fb
    rows = [('https://www.facebook.com/groups/123456789/', 'Bát Tự Việt Nam'), ('https://www.facebook.com/groups/joins/', 'Your groups'),
            ('https://www.facebook.com/groups/northwind/?ref=bookmarks', 'Northwind Parents'), ('https://www.facebook.com/groups/123456789/', 'dup'),
            ('https://www.facebook.com/groups/555/user/777/', 'someone'), ('https://www.facebook.com/groups/999/', 'Last active 3 hours ago'), ('https://example.com/groups/1/', 'x')]
    assert mod.parse_groups(rows) == {'123456789': 'Bát Tự Việt Nam', 'northwind': 'Northwind Parents'}

def test_parse_posts(fb):
    mod, _ = fb
    raw = [{'text': 'App crashes when I open the chart See more', 'links': ['https://www.facebook.com/groups/123/user/100042/', 'https://www.facebook.com/groups/123/posts/98765432101/?__cft__=x'],
            'author': 'Nguyen A', 'author_href': 'https://www.facebook.com/groups/123/user/100042/?__tn__=R'},
           {'text': 'same post again', 'links': ['https://www.facebook.com/groups/123/permalink/98765432101/'], 'author': 'B', 'author_href': ''},
           {'text': '', 'links': ['https://www.facebook.com/groups/123/posts/11111111/'], 'author': 'C', 'author_href': ''},  # photo only
           {'text': 'no permalink', 'links': ['https://www.facebook.com/groups/123/'], 'author': 'D', 'author_href': ''},
           {'text': 'Profile link author', 'links': ['https://www.facebook.com/groups/123/permalink/22222222/'], 'author': 'E', 'author_href': 'https://www.facebook.com/profile.php?id=5555&x=1'}]
    assert mod.parse_posts(raw, '123') == [
        {'id': '98765432101', 'text': 'App crashes when I open the chart', 'sender': 'Nguyen A', 'sender_id': '100042'},
        {'id': '22222222', 'text': 'Profile link author', 'sender': 'E', 'sender_id': '5555'}]

def test_blocked(fb):
    mod, _ = fb
    for u in ('https://www.facebook.com/checkpoint/828281030927956/', 'https://www.facebook.com/login/?next=x', 'https://www.facebook.com/login.php'): assert mod.blocked(u)
    assert not mod.blocked('https://www.facebook.com/groups/joins/')

def test_auth_connect_and_cookies(fb, monkeypatch):
    mod, tmp = fb; c = TestClient(mod.app); H = {'authorization': 'Bearer tok'}
    assert c.get('/sessions').status_code == 401 and c.get('/health').status_code == 200
    bad = c.post('/sessions/k1/connect', headers=H, json={'tenant': 't', 'staff': 's', 'c_user': 'abc', 'xs': 'short'}); assert bad.status_code == 400
    async def ok_run(s, groups_only=False): s.status = 'connected'; s.groups = {'123': {'name': 'G'}}; s.last_sync = 1
    monkeypatch.setattr(mod, 'run', ok_run)
    r = c.post('/sessions/k1/connect', headers=H, json={'tenant': 't', 'staff': 's', 'c_user': '100012345678', 'xs': '12%3AabcDEF_xyz%3A2%3A1700000000%3A-1%3A1'}).json()
    assert r['status'] == 'connected'
    ck = tmp / 's' / 'k1' / 'cookies.json'; assert json.loads(ck.read_text())['c_user'] == '100012345678' and oct(ck.stat().st_mode & 0o777) == '0o600'
    assert 'xs' not in json.dumps(c.get('/sessions/k1/status', headers=H).json())                       # cookies never returned
    assert c.get('/sessions/k1/chats', headers=H).json()['chats'] == [{'id': 'fb:123', 'name': 'G', 'kind': 'group', 'members': None, 'last_at': None}]
    assert c.put('/sessions/k1/follow', headers=H, json={'ids': ['fb:123', 'fb:../x', 'zl:1']}).json() == {'followed': 1}
    async def blocked_run(s, groups_only=False): s.status, s.error = 'needs_reconnect', 'Facebook asked to log in or check the account'
    monkeypatch.setattr(mod, 'run', blocked_run)
    r = c.post('/sessions/k2/connect', headers=H, json={'tenant': 't', 'staff': 's2', 'c_user': '100012345679', 'xs': '12%3AabcDEF_xyz%3A2%3A1700000000%3A-1%3A1'}).json()
    assert r['status'] == 'needs_reconnect' and not (tmp / 's' / 'k2' / 'cookies.json').exists()          # cookies that do not work are deleted
    assert c.delete('/sessions/k1', headers=H).json() == {'status': 'disconnected'} and not (tmp / 's' / 'k1').exists()
