"""Brain logins as the model credential of a build job.

A Website Builder staff can have a Claude Code brain (a profile under ~/.palverse-brains/<brain id>). The brain is only the
processor: the build still runs in the site's own gVisor workspace, and the login stays on the host. The gateway gets the
access token for that job only, in memory. Claude Code logins expire every few hours, so the token is refreshed by the
Claude CLI itself (it owns the refresh token and the profile's lock), never by this module."""
import asyncio, json, os, re, tempfile, time
from pathlib import Path

BRAIN_PROFILES = Path(os.environ.get('RA_BRAIN_PROFILES', str(Path.home() / '.palverse-brains')))
PROFILE_RE = re.compile(r'brain_[0-9a-f]{32}')
AUTHS = ('login', 'credentials_file', 'setup_token')
TOKEN_RE = re.compile(r'[!-~]{20,4096}')
FRESH_S = 600  # hand over a token only with at least this long left; the gateway gets a renewed one while the job runs
_locks = {}


class BrainLoginError(Exception):
    pass


def valid(profile, auth):
    return isinstance(profile, str) and bool(PROFILE_RE.fullmatch(profile)) and auth in AUTHS and (BRAIN_PROFILES / profile).is_dir()


def _private(path):
    st = path.stat()
    if st.st_mode & 0o077: raise BrainLoginError(f'{path.name} in the brain profile must be mode 600')
    return path.read_text(encoding='utf-8')


def _read(profile, auth):
    """-> (token, seconds left or None for a long-lived setup token)"""
    d = BRAIN_PROFILES / profile
    try:
        if auth == 'setup_token':
            tok = _private(d / 'setup-token').strip(); left = None
        else:
            o = json.loads(_private(d / '.credentials.json'))['claudeAiOauth']
            tok, left = o['accessToken'], o['expiresAt'] / 1000 - time.time()
    except (OSError, ValueError, KeyError, TypeError):
        raise BrainLoginError('the brain has no usable Claude login on the builder; sign it in again in Remote Agents')
    if not isinstance(tok, str) or not TOKEN_RE.fullmatch(tok): raise BrainLoginError('the brain login on the builder is not valid')
    return tok, left


async def _cli_refresh(profile, claude_bin):
    """One tiny request through the CLI with the brain's profile: the CLI renews its login when it is close to expiry."""
    with tempfile.TemporaryDirectory() as cwd:
        env = {k: os.environ[k] for k in ('HOME', 'PATH', 'LANG') if k in os.environ}
        env.update(CLAUDE_CONFIG_DIR=str(BRAIN_PROFILES / profile), PATH=os.path.dirname(claude_bin) + ':' + env.get('PATH', os.defpath))
        p = await asyncio.create_subprocess_exec(
            claude_bin, '-p', '--model', 'claude-haiku-5-5', '--tools', '', '--no-session-persistence', '--strict-mcp-config',
            '--setting-sources', '', '--output-format', 'json', 'Reply OK', cwd=cwd, env=env,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        try: await asyncio.wait_for(p.wait(), 120)
        except asyncio.TimeoutError:
            p.kill(); await p.wait()


async def token(profile, auth, claude_bin, fresh_s=FRESH_S, refresh=_cli_refresh):
    """A brain access token with at least fresh_s seconds left (refreshing through the CLI when needed)."""
    if not valid(profile, auth): raise BrainLoginError('the brain is not set up on the builder')
    async with _locks.setdefault(profile, asyncio.Lock()):
        tok, left = await asyncio.to_thread(_read, profile, auth)
        if left is None or left > fresh_s: return tok
        await refresh(profile, claude_bin)
        tok, left = await asyncio.to_thread(_read, profile, auth)
        if left > 120: return tok  # renewed, or still enough for the next requests; the keeper tries again
        raise BrainLoginError('the brain login expired and could not be renewed; sign it in again in Remote Agents')
