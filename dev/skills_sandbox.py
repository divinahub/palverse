"""Local sandbox for agent skills (docs/agent-skills.md). Touches no production data.

Runs the agent-host code (sitebuilder/service/remote_agents.py) on this machine with YOUR Claude login and the repo's skills/,
as an agent (tenant `sandbox`, staff `alex`, workspace in SANDBOX_HOME), plus a local copy of the Palverse mail API that uses the
same IMAP code as api-py/app.py, for the email skill. Sending email is always refused here (drafts only).

  .venv\\Scripts\\python.exe dev\\skills_sandbox.py "Check my inbox and summarise the 3 newest emails"
  .venv\\Scripts\\python.exe dev\\skills_sandbox.py --continue "Draft a short reply to the newest one"
  .venv\\Scripts\\python.exe dev\\skills_sandbox.py --tools email,remote-chrome "Screenshot example.com and email me what you see"
  .venv\\Scripts\\python.exe dev\\skills_sandbox.py --list            the skills catalog (as Palverse would show it)

Mailbox login: <drive you run from>:\\secrets\\mail\\alex.env with MAIL_USER=... and MAIL_PASS=... (the file Palverse uses for Alex,
api-py/app.py MAIL_DEF). Create it yourself; it is never printed. Chrome needs the Grid (/opt/selenium-client), so on this PC
it shows as unavailable unless you run a local Remote Agents run (dev/remote_agents_dev.py) on Linux/macOS.
Env: CLAUDE_BIN (default: claude on PATH, else the VS Code extension's claude.exe), SANDBOX_HOME (~/.palverse-local/skills-sandbox),
MODEL (sonnet), SANDBOX_FROM_NAME (Alex from Acme)."""
import argparse, asyncio, glob, json, os, secrets, shutil, socket, sys, threading, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get('SANDBOX_HOME') or Path.home() / '.palverse-local' / 'skills-sandbox')
STAFF, TENANT, BOX_ID = 'alex', 'sandbox', 'brain'  # BOX_ID: Alex's mailbox in api-py/app.py MAIL_DEF
os.environ.setdefault('RA_SKILLS_DIR', str(REPO / 'skills'))
sys.path.insert(0, str(REPO / 'sitebuilder' / 'service'))
import remote_agents as RA, skills as SK  # noqa: E402


def claude_bin():
    found = os.environ.get('CLAUDE_BIN') or shutil.which('claude')
    if found: return found
    ext = sorted(glob.glob(str(Path.home() / '.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude*')))
    if ext: return ext[-1]
    sys.exit('No Claude Code found. Set CLAUDE_BIN to claude(.exe).')


# ---------------------------------------------------------------- local mail API (same paths and shapes as palverse.io /api/mail)
def mail_app(token):
    os.environ.update(MONGO_URL='mongodb://unused', PV_APP=str(REPO / 'api'), PV_SITE=str(REPO / 'site'),
                      PV_SECRETS=str(Path.home() / '.palverse-local' / 'secrets'))
    sys.path.insert(0, str(REPO / 'api-py'))
    import app as P  # Palverse's own IMAP helpers; no database is used here
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
    box = P.mail_cfg()['palverse'][BOX_ID]
    try: box['address'] = P.mail_creds(box)[0] or box.get('address')  # the login in secrets/mail/alex.env (e.g. alex@example.com)
    except OSError: pass
    name = os.environ.get('SANDBOX_FROM_NAME', 'Alex from Acme')
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    J = lambda code, o: JSONResponse(o, status_code=code)
    call = lambda f, *a: asyncio.to_thread(f, *a)

    @api.middleware('http')
    async def auth(req: Request, nxt):
        if req.headers.get('authorization', '') != 'Bearer ' + token: return J(401, {'error': 'invalid token'})
        try: return await nxt(req)
        except FileNotFoundError: return J(503, {'error': 'mailbox credentials not installed (secrets/mail/alex.env)'})
        except Exception as e: print(f'  [mail api] {type(e).__name__}: {e}', flush=True); return J(502, {'error': 'mail server refused the login or command'})

    S = f'/api/mail/{BOX_ID}'
    @api.get('/api/mail')
    async def boxes(): return {'mailboxes': [P.mail_pub(BOX_ID, box)]}
    @api.get(S + '/settings')
    async def settings():
        why = P.mail_name_check(name); return {'from_name': name, 'signature': '', 'name_ok': not why, 'reasons': why}
    @api.get(S + '/folders')
    async def folders():
        def fo():
            m = P._imap(box)
            try: return {'folders': [f['name'] for f in P._folders(m)], 'drafts': P._drafts(m)}
            finally: m.logout()
        return await call(fo)
    @api.get(S + '/messages')
    async def messages(folder: str = 'INBOX', page: int = 1, size: int = 20, unread: str = ''):
        return await call(P.mail_list, box, folder, max(1, page), min(50, max(1, size)), unread in ('1', 'true'))
    @api.get(S + '/messages/{uid}')
    async def read(uid: int, folder: str = 'INBOX', mark: str = ''):
        r = await call(P.mail_read, box, folder, uid, mark in ('1', 'true')); return r or J(404, {'error': 'message not found'})
    @api.post(S + '/messages/{uid}/read')
    async def flag(uid: int, req: Request):
        o = await req.json(); ok = await call(P.mail_flag, box, o.get('folder') or 'INBOX', uid, o.get('seen', True) is not False)
        return J(200 if ok else 404, {'ok': ok})
    @api.post(S + '/check')
    async def check(req: Request):
        o = await req.json(); rules = P.mail_rules(o.get('subject'), str(o.get('body') or ''), P.mail_name_check(name))
        bad = sum(not r['ok'] for r in rules)
        return {'verdict': 'Looks good' if bad == 0 else 'Could land in spam' if bad <= 2 else 'Likely spam', 'rules': rules, 'ai': None}
    @api.post(S + '/drafts')
    async def draft(req: Request):
        o = await req.json(); return J(201, await call(P.mail_draft, {**box, 'name': name}, o))
    @api.delete(S + '/drafts/{uid}')
    async def undraft(uid: int):
        ok = await call(P.mail_del_draft, box, uid); return J(200 if ok else 404, {'deleted': ok})
    @api.post(S + '/send')
    async def send(): return J(403, {'error': 'agent sending disabled until owner approves', 'agent_send_enabled': False})  # never sends here
    return api


def serve(api):
    import uvicorn
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(api, host='127.0.0.1', port=port, log_level='warning'))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started: return port
        time.sleep(0.05)
    sys.exit('The local mail API did not start.')


# ---------------------------------------------------------------- agent session
class Req:
    def __init__(self, o): self.data = json.dumps(o).encode()
    async def body(self): return self.data


def show(e):
    k = e['kind']
    if k == 'tool': print(f"\n▶ {e['name']}: {e['text']}")
    elif k == 'tool_result': print(('  ✗ ' if e['error'] else '  ← ') + e['text'][:1500].replace('\n', '\n    '))
    elif k == 'text': print('\n' + e['text'])
    elif k == 'result': print(f"\n— {'failed' if e['error'] else 'done'} · {e.get('turns')} turns · ${e.get('cost') or 0:.3f} · {(e.get('ms') or 0) / 1000:.0f}s")


async def run(prompt, tools, cont):
    svc = RA.RemoteAgents(str(HOME), claude_bin=claude_bin())
    last = HOME / 'last.json'
    token = 'pvs_' + secrets.token_urlsafe(32)
    env = {}
    if any('mail' in s['grants'] for t, s in SK.load()[0].items() if t in tools):
        env = {'PALVERSE_API': f'http://127.0.0.1:{serve(mail_app(token))}', 'PALVERSE_TOKEN_MAIL': token}
    try:
        cid = json.loads(last.read_text())['id'] if cont and last.is_file() else None
        if cid:
            r = await svc.claude_message(cid, Req({'tenant': TENANT, 'prompt': '[Sam · owner] ' + prompt, 'skill_env': env}))
        else:
            names = ', '.join(s['summary'] for t, s in SK.load()[0].items() if t in tools) or 'no extra tools'
            intro = (f'You are Alex, an AI staff member in Palverse. Messages reach you from the skills sandbox (Sam); reply in plain text, '
                     f'short unless asked. You can create and edit files and folders in your own workspace (the current folder). You can use {names}.\n\n')
            r = await svc.claude_new(Req({'tenant': TENANT, 'prompt': intro + '[Sam · owner] ' + prompt, 'model': os.environ.get('MODEL', 'sonnet'),
                                          'brain': {'profile': None, 'auth': 'login', 'tools': tools, 'name': 'sandbox'}, 'agent': STAFF, 'skill_env': env}))
        o = json.loads(r.body)
        if 'id' not in o: sys.exit('Could not start: ' + o.get('error', str(o)))
        cid = o['id']; last.write_text(json.dumps({'id': cid}))
        print(f'Session {cid} · tools {tools} · workspace {svc.agents_root / TENANT / STAFF / "work"}')
        after = 0
        while True:
            await asyncio.sleep(0.5)
            d = await svc.claude_get(cid, after); d = json.loads(d.body) if hasattr(d, 'body') else d
            for e in d['events']: show(e)
            after = d['next']
            if d['session']['status'] != 'running':
                if d['session'].get('error'): print('Error:', d['session']['error'])
                break
    finally:
        await svc.stop()


def main():
    ap = argparse.ArgumentParser(description='Agent skills sandbox (local, no production data).')
    ap.add_argument('prompt', nargs='?'); ap.add_argument('--tools', default='email')
    ap.add_argument('--continue', dest='cont', action='store_true', help='follow-up in the last conversation')
    ap.add_argument('--list', action='store_true', help='show the skills catalog')
    a = ap.parse_args()
    HOME.mkdir(parents=True, exist_ok=True)
    if a.list or not a.prompt: print(json.dumps(SK.catalog(), indent=1, ensure_ascii=False)); return
    tools = sorted({t.strip() for t in a.tools.split(',') if t.strip()})
    if not SK.known(tools): sys.exit(f'Unknown tools {tools}; see --list')
    asyncio.run(run(a.prompt, tools, a.cont))


if __name__ == '__main__':
    main()
