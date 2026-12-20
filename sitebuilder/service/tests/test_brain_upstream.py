"""Brain login hand-over for build jobs. Run: pytest -q sitebuilder/service/tests/test_brain_upstream.py"""
import asyncio, json, os, sys, time
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import brain_upstream as bu

P = 'brain_' + 'a' * 32
TOK = 'sk-ant-oat01-' + 'x' * 30

def creds(d, tok=TOK, left=3600, mode=0o600):
    f = d / P / '.credentials.json'; f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps({'claudeAiOauth': {'accessToken': tok, 'refreshToken': 'r', 'expiresAt': (time.time() + left) * 1000}})); f.chmod(mode)

@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(bu, 'BRAIN_PROFILES', tmp_path); bu._locks.clear(); return tmp_path

def run(c): return asyncio.run(c)

def test_valid_needs_known_auth_and_profile_dir(home):
    assert not bu.valid(P, 'login'); creds(home)
    assert bu.valid(P, 'login') and bu.valid(P, 'credentials_file') and not bu.valid(P, 'token') and not bu.valid('../x', 'login')

def test_fresh_token_returned_without_refresh(home):
    creds(home); called = []
    async def refresh(*a): called.append(a)
    assert run(bu.token(P, 'login', 'claude', refresh=refresh)) == TOK and not called

def test_near_expiry_refreshes_through_cli(home):
    creds(home, left=200)
    async def refresh(profile, binary): creds(home, tok=TOK + '2', left=8 * 3600)
    assert run(bu.token(P, 'credentials_file', 'claude', refresh=refresh)) == TOK + '2'

def test_expired_and_not_renewed_fails(home):
    creds(home, left=30)
    async def refresh(*a): pass
    with pytest.raises(bu.BrainLoginError): run(bu.token(P, 'login', 'claude', refresh=refresh))

def test_world_readable_login_is_refused(home):
    creds(home, mode=0o644)
    with pytest.raises(bu.BrainLoginError): run(bu.token(P, 'login', 'claude'))

def test_setup_token(home):
    (home / P).mkdir(); f = home / P / 'setup-token'; f.write_text(TOK + '\n'); f.chmod(0o600)
    assert run(bu.token(P, 'setup_token', 'claude')) == TOK
