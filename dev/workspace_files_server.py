"""For frontend/workspace-files.ui.mjs: the real workspace code of both servers on this machine, without accounts or Mongo.
python dev/workspace_files_server.py host <port> <data folder>      the agent host's /agents/agent/... routes
python dev/workspace_files_server.py web <port> <host port>         palverse.io's /api/wiring/a/workspace..."""
import json, pathlib, sys, types
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

ROOT, (_, what, port, arg) = pathlib.Path(__file__).parents[1], sys.argv
app = FastAPI()
if what == 'host':
    sys.path.insert(0, str(ROOT / 'sitebuilder/service'))
    import mongomock, remote_agents as RA
    s = RA.RemoteAgents(arg, grid=object(), db=mongomock.MongoClient()['p']); app.include_router(s.router)

    @app.post('/working/{yes}')
    def working(yes: int): s.agent_working = lambda *a: bool(yes); return {}
else:
    sys.path.insert(0, str(ROOT / 'api-py'))
    import remote_agents as RAG, staff_wiring as SW, workspace_files as WSF
    RAG.config = lambda A, *a: {'url': f'http://127.0.0.1:{arg}', 'token': 'dev'}
    SW.announce = lambda A, T, staff, change, by=None: print('NOTICE', change, flush=True)

    async def jbody(req, lim=8192): return json.loads(await req.body() or b'{}')
    A = types.SimpleNamespace(J=lambda code, o: JSONResponse(o, code), jbody=jbody)

    @app.api_route('/api/wiring/a/workspace{rest:path}', methods=['GET', 'POST', 'PUT', 'DELETE'])
    async def ws(req: Request, rest: str): return await WSF.owner_api(A, req, '/workspace' + rest, req.method, 't1', 'a', 'ada@x.io')
uvicorn.run(app, host='127.0.0.1', port=int(port), log_level='warning')
