"""The agent host of the self-hosted bundle (docker-compose.prod.yml, service `agent`): only the agent routes of the builder service
(remote_agents.py, /agents/*: Claude Code and Codex brains, their sign-in, agent sessions and workspaces, skills) behind a bearer token.
No Website Builder, transcripts or remote Chrome. Env: RA_HOME (data folder), RA_TOKEN or RA_TOKEN_FILE (the token the API sends),
SB_MONGO_URL, RA_SANDBOX_MODE=inplace (this container is the sandbox: remote_agents.py). Run: uvicorn agent_host:app --port 8791"""
import asyncio, hmac, os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from remote_agents import RemoteAgents

TOKEN = (os.environ.get('RA_TOKEN') or (Path(os.environ['RA_TOKEN_FILE']).read_text(encoding='utf-8') if os.environ.get('RA_TOKEN_FILE') else '')).strip()
if len(TOKEN) < 32: raise SystemExit('The agent token (RA_TOKEN, from PV_AGENT_TOKEN in .env) is missing or too short: run ./install.sh')
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
agents = RemoteAgents(os.environ.get('RA_HOME', '/data'))
app.include_router(agents.router)


@app.get('/health')
async def health(): return {'ok': True}


@app.get('/agents/self')
async def about(): return {'restart': True, 'bundle': True}  # the API offers Restart Gateway (menu → System status)


@app.post('/agents/restart')
async def restart():
    """Restart Gateway: running turns stop, then this process ends; Docker starts the container again (restart: unless-stopped)."""
    async def later():
        await asyncio.sleep(0.5)
        try: await agents.stop()
        finally: os._exit(0)
    asyncio.get_running_loop().create_task(later())
    return {'ok': True}


@app.middleware('http')
async def auth(req: Request, call_next):
    if req.url.path == '/health': return await call_next(req)
    a = req.headers.get('authorization', '')
    if not (a.startswith('Bearer ') and hmac.compare_digest(a[7:].encode(), TOKEN.encode())):
        return JSONResponse({'error': 'unauthorized'}, status_code=401)
    return await call_next(req)


@app.on_event('shutdown')
async def stop(): await agents.stop()
