"""POST /api/issues/<id>/proceed (docs/mobile-api.md): a person's yes to finished work whose agent asked for one, through the real
router with an in-memory Mongo. Only finished work, only signed in, never another workspace's. Run like agent_chat_test.py."""
import asyncio, json, os, sys; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
os.environ['PV_EDITION'] = 'self'
import app as A
from mongomock_motor import AsyncMongoMockClient
from starlette.requests import Request

async def call(method, path, body=None, cookie='', bearer=''):
    data = json.dumps(body).encode() if body is not None else b''
    h = [(b'content-type', b'application/json'), (b'host', b'palverse.io')] + ([(b'cookie', cookie.encode())] if cookie else [])
    if bearer: h.append((b"authorization", ("Bearer " + bearer).encode()))
    sent = []
    async def rcv():
        if sent: return {'type': 'http.disconnect'}
        sent.append(1); return {'type': 'http.request', 'body': data, 'more_body': False}
    req = Request({'type': 'http', 'method': method, 'path': path, 'raw_path': path.encode(), 'query_string': b'', 'headers': h, 'scheme': 'https', 'server': ('palverse.io', 443), 'client': ('1.2.3.4', 1)}, rcv)
    r = await A.handle(req, path.lstrip('/'))
    try: return r.status_code, json.loads(r.body or b'{}'), r.headers
    except ValueError: return r.status_code, r.body, r.headers  # a download


async def main():
    db = AsyncMongoMockClient()['palverse']; A.db = db
    for k, v in {'TEN': 'tenants', 'MEM': 'memberships', 'ISS': 'issues', 'VER': 'versions', 'CNT': 'counters', 'EV': 'events', 'XB': 'bots_extra', 'MA': 'model_assignments', 'BA': 'bot_archive',
                 'BT': 'bot_tokens', 'CHAT': 'chat', 'BMG': 'bot_managers', 'CONN': 'bot_conn', 'BCF': 'bill_config', 'BAC': 'bill_accounts'}.items():
        setattr(A, k, db[v])
    await A.setup_workspaces(A.OWNER_EMAIL, 'Lotus Tea', 'Ada', 'Mia')
    T, boss = A.DEF_T, A.tbots(A.DEF_T)[0]['id']
    ck = A.session_cookie(A.OWNER_EMAIL).split(';')[0] + '; pv_t=' + T
    done = {'tenant_id': T, 'title': 'Winter post', 'type': 'feature', 'status': 'done', 'assignee': boss, 'raised_by': 'captain', 'history': [],
            'approval': {'ask': 'Post it now?', 'by': boss, 'ts': 1}}
    await db.issues.insert_many([{**done, 'id': 1}, {**done, 'id': 2, 'status': 'open'}, {**done, 'id': 3, 'tenant_id': 'other'}])

    assert (await call('POST', '/api/issues/1/proceed', {}))[0] == 401
    code, d, _ = await call('POST', '/api/issues/1/proceed', {'note': 'Yes, post it'}, cookie=ck)
    assert code == 200 and d['status'] == 'open' and 'approval' not in d, d
    assert (d['history'][-1]['from'], d['history'][-1]['to'], d['history'][-1]['text']) == ('done', 'open', 'Yes, post it'), d
    assert (await call('POST', '/api/issues/1/proceed', {}, cookie=ck))[0] == 409  # already going on
    assert (await call('POST', '/api/issues/2/proceed', {}, cookie=ck))[0] == 409
    assert (await call('POST', '/api/issues/3/proceed', {}, cookie=ck))[0] == 404 and (await db.issues.find_one({'id': 3}))['status'] == 'done'
    print('issue proceed OK')

asyncio.run(main())
