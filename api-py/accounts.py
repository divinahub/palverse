"""Email + password accounts (no Firebase needed) and the first-run setup.

- First run: no platform owner yet (no PV_OWNER_EMAIL, nothing in system_settings 'owner'). Every page goes to /setup, which asks for
  the setup token (PV_SETUP_TOKEN, written by install.sh, or one printed in the API log), an email, a password and a workspace name.
  That person becomes the platform owner and gets their workspace.
- Sign-in: POST /api/auth/password. Passwords are scrypt hashes; tries are limited per IP and per email.
- Invites: an owner invites a member; with password sign-in on they get a one-time link (7 days) to set their password.
Collections: auth_users {email, pw, created, updated}, auth_tokens {hash, email, purpose: 'invite', expire_at},
system_settings {_id: 'owner', email, created}."""
import base64, hashlib, hmac, os, re, secrets, time
from datetime import datetime, timedelta, timezone

EMAIL_RE = re.compile(r'[^@\s]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}')
PW_MIN, PW_MAX = 10, 200
INVITE_DAYS = 7
SCRYPT = {'n': 2 ** 15, 'r': 8, 'p': 1, 'maxmem': 64 * 1024 * 1024}
_tries: dict = {}  # (kind, key) -> [ms]: failed sign-ins, per IP and per email


def now_ms(): return int(time.time() * 1000)


def users(A): return A.db.auth_users
def tokens(A): return A.db.auth_tokens


async def ensure_indexes(A):
    await users(A).create_index('email', unique=True)
    await users(A).create_index('chat_sessions', sparse=True)
    await tokens(A).create_index('hash', unique=True)
    await tokens(A).create_index('expire_at', expireAfterSeconds=0)


# ---------------------------------------------------------------- passwords
def hash_pw(pw):
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, dklen=32, **SCRYPT)
    return 'scrypt$' + base64.b64encode(salt).decode() + '$' + base64.b64encode(h).decode()


def check_pw(pw, stored):
    try:
        kind, salt, h = stored.split('$')
        if kind != 'scrypt': return False
        got = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), dklen=32, **SCRYPT)
        return hmac.compare_digest(got, base64.b64decode(h))
    except Exception: return False


def pw_problem(pw):
    """-> a reason the password is not good enough, or None."""
    if not isinstance(pw, str) or len(pw) < PW_MIN: return f'Use at least {PW_MIN} characters.'
    if len(pw) > PW_MAX: return f'Use at most {PW_MAX} characters.'
    if len(set(pw)) < 5: return 'Use more different characters.'
    return None


async def set_password(A, email, pw):
    await users(A).update_one({'email': email}, {'$set': {'pw': hash_pw(pw), 'updated': now_ms(), 'chat_sessions': []}, '$setOnInsert': {'created': now_ms()}}, upsert=True)


def limited(kind, key, n, window_ms):
    t = [x for x in _tries.get((kind, key), []) if now_ms() - x < window_ms]
    _tries[(kind, key)] = t
    return len(t) >= n


def failed(kind, key): _tries.setdefault((kind, key), []).append(now_ms())


# ---------------------------------------------------------------- the platform owner and first-run setup
async def load_owner(A):
    """PV_OWNER_EMAIL wins; else the owner chosen at setup. None: setup has not run yet."""
    if A.OWNER_EMAIL: return A.OWNER_EMAIL
    d = await A.db.system_settings.find_one({'_id': 'owner'}) or {}
    return d.get('email')


def setup_token(A):
    """The token /setup asks for: PV_SETUP_TOKEN (install.sh writes it to .env), else one made now and printed in the API log."""
    if not getattr(A, '_SETUP_TOKEN', None):
        A._SETUP_TOKEN = os.environ.get('PV_SETUP_TOKEN', '').strip() or secrets.token_urlsafe(18)
        if not os.environ.get('PV_SETUP_TOKEN'):
            print(f'\n  Palverse first-run setup: open {(A.ORIGINS[0] if A.ORIGINS else "")}/setup and enter this setup token:\n\n      {A._SETUP_TOKEN}\n', flush=True)
    return A._SETUP_TOKEN


async def complete_setup(A, o, ip):
    """POST /api/setup {token, email, password, workspace, name?, agent?} -> (status, body, email or None). agent: the name of the
    workspace's first AI agent, the boss (self-hosted edition)."""
    if A.OWNER_EMAIL: return 409, {'error': 'Palverse is already set up. Sign in instead.'}, None
    if limited('setup', ip, 10, 15 * 60000): return 429, {'error': 'Too many tries. Wait 15 minutes.'}, None
    tok, em, pw = str(o.get('token') or '').strip(), str(o.get('email') or '').strip().lower(), o.get('password')
    ws, name = re.sub(r'\s+', ' ', str(o.get('workspace') or '')).strip()[:60], re.sub(r'\s+', ' ', str(o.get('name') or '')).strip()[:60]
    if not tok or not hmac.compare_digest(tok, setup_token(A)): failed('setup', ip); return 403, {'error': 'That setup token is not right. Copy it from the install output.'}, None
    if not EMAIL_RE.fullmatch(em): return 400, {'error': 'Enter your email address.'}, None
    if (why := pw_problem(pw)): return 400, {'error': why}, None
    if len(ws) < 2: return 400, {'error': 'Give your workspace a name (your company or team).'}, None
    r = await A.db.system_settings.update_one({'_id': 'owner'}, {'$setOnInsert': {'email': em, 'created': now_ms()}}, upsert=True)
    if not r.upserted_id: return 409, {'error': 'Palverse is already set up. Sign in instead.'}, None  # two setups at once: the first wins
    await set_password(A, em, pw)
    A.OWNER_EMAIL = em
    await A.setup_workspaces(em, ws, name, re.sub(r'\s+', ' ', str(o.get('agent') or '')).strip()[:40])
    print('first-run setup done: platform owner', em, flush=True)
    return 201, {'ok': True, 'email': em}, em


# ---------------------------------------------------------------- sign-in and invites
async def sign_in(A, o, ip):
    """POST /api/auth/password {email, password} -> (status, body, email or None)."""
    em, pw = str(o.get('email') or '').strip().lower(), str(o.get('password') or '')
    if limited('ip', ip, 20, 15 * 60000) or limited('email', em, 8, 15 * 60000):
        return 429, {'error': 'Too many tries. Wait 15 minutes, then try again.'}, None
    u = await users(A).find_one({'email': em}) if EMAIL_RE.fullmatch(em) else None
    if not u or not check_pw(pw, u.get('pw') or ''):
        failed('ip', ip); failed('email', em)
        return 401, {'error': 'That email and password do not match.'}, None
    body = {'ok': True, 'email': em}
    if o.get('desktop') == 'chat':
        token = 'pvchat_' + secrets.token_urlsafe(32)
        # Match the verified password to avoid racing a password reset.
        result = await users(A).update_one({'email': em, 'pw': u['pw']},
                                            {'$addToSet': {'chat_sessions': hashlib.sha256(token.encode()).hexdigest()}})
        if not result.matched_count: return 401, {'error': 'Sign in again.'}, None
        body['chat_token'] = token
    return 200, body, em


async def chat_session(A, authorization, revoke=False):
    if not re.fullmatch(r'Bearer pvchat_[A-Za-z0-9_-]{43}', authorization): return None
    digest = hashlib.sha256(authorization[7:].encode()).hexdigest()
    if revoke:
        await users(A).update_one({'chat_sessions': digest}, {'$pull': {'chat_sessions': digest}})
        return None
    user = await users(A).find_one({'chat_sessions': digest}, {'email': 1})
    return user['email'] if user else None


async def invite_link(A, email, by):
    """A one-time link for an invited member to set their password (and for a forgotten one, made by an owner)."""
    tok = secrets.token_urlsafe(24)
    await tokens(A).insert_one({'hash': hashlib.sha256(tok.encode()).hexdigest(), 'email': email, 'purpose': 'invite', 'by': by,
                                'created': now_ms(), 'expire_at': datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)})
    return f'{A.ORIGINS[0] if A.ORIGINS else ""}/setup?invite={tok}'


async def redeem(A, o, ip):
    """POST /api/auth/password/set {invite, password} -> (status, body, email or None)."""
    if limited('redeem', ip, 20, 15 * 60000): return 429, {'error': 'Too many tries. Wait 15 minutes.'}, None
    tok, pw = str(o.get('invite') or ''), o.get('password')
    if (why := pw_problem(pw)): return 400, {'error': why}, None  # checked first: a weak password does not use up the link
    d = await tokens(A).find_one_and_delete({'hash': hashlib.sha256(tok.encode()).hexdigest(), 'purpose': 'invite'}) if tok else None
    if not d or d['expire_at'].replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        failed('redeem', ip); return 410, {'error': 'This link was already used or has expired. Ask the workspace owner for a new one.'}, None
    await set_password(A, d['email'], pw)
    return 200, {'ok': True, 'email': d['email']}, d['email']


async def invite_info(A, tok):
    d = await tokens(A).find_one({'hash': hashlib.sha256(str(tok or '').encode()).hexdigest(), 'purpose': 'invite'}, {'email': 1})
    return {'email': d['email']} if d else None


async def change_password(A, email, o):
    """PUT /api/me/password {current, password} (signed in)."""
    u = await users(A).find_one({'email': email}) or {}
    if u.get('pw') and not check_pw(str(o.get('current') or ''), u['pw']): return 403, {'error': 'Your current password is not right.'}
    if (why := pw_problem(o.get('password'))): return 400, {'error': why}
    await set_password(A, email, o['password'])
    return 200, {'ok': True}
