"""Local Remote Agents service for a local Remote Agents run (dev/remote_agents_dev.py): the same router as the builder service
(sitebuilder/service/remote_agents.py) behind a bearer token, with Chrome on the Selenium Grid (through an SSH tunnel)
and Claude Code from this machine. Env: RA_HOME, RA_TOKEN_FILE, RA_SELENIUM_ENV, RA_CLAUDE_BIN."""
import hmac, os, sys
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sitebuilder' / 'service'))
from remote_agents import RemoteAgents

TOKEN = Path(os.environ['RA_TOKEN_FILE']).read_text().strip()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
agents = RemoteAgents(os.environ['RA_HOME'])
app.include_router(agents.router)

@app.middleware('http')
async def auth(req: Request, call_next):
    a = req.headers.get('authorization', '')
    if not (a.startswith('Bearer ') and hmac.compare_digest(a[7:].encode(), TOKEN.encode())):
        return JSONResponse({'error': 'unauthorized'}, status_code=401)
    return await call_next(req)

@app.on_event('shutdown')
async def stop(): await agents.stop()
