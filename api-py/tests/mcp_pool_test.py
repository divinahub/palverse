"""Workspace MCP pool (mcp_pool.py): token and OAuth servers (discovery, registration, PKCE, refresh), the settings API,
an agent's choice and the per-turn config. A fake MCP + OAuth server (no network), in-memory Mongo.
Run: PV_SRV=api-py python api-py/tests/mcp_pool_test.py"""
import asyncio, base64, hashlib, json, os, sys, types, urllib.parse; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import mcp_pool as MP

ISS = 'https://brain.example'
codes, issued = {}, {'access': 0}
def fake_http(method, url, body=None, headers=None, form=False):
    h = headers or {}
    if not url.startswith(C2) and url.endswith('/.well-known/oauth-protected-resource'): return 200, {}, json.dumps({'resource': ISS + '/mcp', 'authorization_servers': [ISS], 'scopes_supported': ['mcp']}).encode()
    if url == ISS + '/.well-known/oauth-authorization-server':
        return 200, {}, json.dumps({'authorization_endpoint': ISS + '/oauth/authorize', 'token_endpoint': ISS + '/oauth/token', 'registration_endpoint': ISS + '/oauth/register'}).encode()
    if url == ISS + '/oauth/register':
        assert body['redirect_uris'] == ['https://palverse.io/api/mcp/callback'] and body['token_endpoint_auth_method'] == 'none'
        assert body['client_name'] == 'Palverse' and body['logo_uri'] == 'https://palverse.io/brand/palverse-logo-192.png' and body['client_uri'] == 'https://palverse.io', body
        issued['reg'] = issued.get('reg', 0) + 1
        return 201, {}, json.dumps({'client_id': 'cid-1'}).encode()
    if url == ISS + '/oauth/token':
        assert form and body['client_id'] == 'cid-1'
        if body['grant_type'] == 'authorization_code':
            v = codes.pop(body['code'], None)
            if not v or base64.urlsafe_b64encode(hashlib.sha256(body['code_verifier'].encode()).digest()).rstrip(b'=').decode() != v: return 400, {}, b'{"error":"invalid_grant"}'
        elif body['grant_type'] == 'refresh_token' and body['refresh_token'] != 'r1': return 400, {}, b'{"error":"invalid_grant"}'
        issued['access'] += 1
        return 200, {}, json.dumps({'access_token': f'a{issued["access"]}', 'refresh_token': 'r1', 'expires_in': 3600}).encode()
    if url in (ISS + '/mcp', 'https://tok.example/mcp'):
        ok = h.get('Authorization') in ('Bearer a1', 'Bearer a2') if url.startswith(ISS) else h.get('X-API-Key') == 'k-123'
        if not ok: return 401, {'WWW-Authenticate': f'Bearer resource_metadata="{ISS}/.well-known/oauth-protected-resource", scope="mcp"'}, b''
        if body.get('method') == 'initialize': return 200, {'Mcp-Session-Id': 's1'}, b'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{}}\n\n'
        if body.get('method') == 'tools/list':
            assert h.get('Mcp-Session-Id') == 's1'
            return 200, {}, json.dumps({'jsonrpc': '2.0', 'id': 2, 'result': {'tools': [{'name': 'atlas_chart', 'description': 'A chart'}]}}).encode()
        return 202, {}, b''
    if url.startswith(C2):  # a sign-in server that takes client ID metadata documents (and must never see a registration)
        doc = 'https://palverse.io/api/mcp/client.json'
        if url.endswith('/.well-known/oauth-protected-resource'): return 200, {}, json.dumps({'resource': C2 + '/mcp', 'authorization_servers': [C2]}).encode()
        if url == C2 + '/.well-known/oauth-authorization-server':
            return 200, {}, json.dumps({'authorization_endpoint': C2 + '/authorize', 'token_endpoint': C2 + '/token', 'registration_endpoint': C2 + '/register',
                                        'client_id_metadata_document_supported': True}).encode()
        if url == C2 + '/token':
            assert form and body['client_id'] == doc and 'client_secret' not in body, body
            return 200, {}, json.dumps({'access_token': 'c2a', 'refresh_token': 'c2r', 'expires_in': 3600}).encode()
        if url == C2 + '/mcp':
            if h.get('Authorization') != 'Bearer c2a': return 401, {'WWW-Authenticate': f'Bearer resource_metadata="{C2}/.well-known/oauth-protected-resource"'}, b''
            if body.get('method') == 'initialize': return 200, {'Mcp-Session-Id': 's2'}, b'{"jsonrpc":"2.0","id":1,"result":{}}'
            if body.get('method') == 'tools/list': return 200, {}, b'{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"apps"}]}}'
            return 202, {}, b''
    raise AssertionError(url)
C2 = 'https://cimd.example'
MP.http = fake_http

class Resp:
    def __init__(s, code, body, h=None): s.status_code, s.body = code, body if isinstance(body, bytes) else json.dumps(body).encode()
class Req:
    def __init__(s, q): s.query_params = q

async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], BASE='https://palverse.io', J=lambda c, o: Resp(c, o), send=lambda c, b, h=None: Resp(c, b),
                              enc_key=lambda v: 'enc:' + v, dec_key=lambda v: v[4:])
    await MP.ensure_indexes(A)
    async def api(method, sub, body=None, T='t1'):
        r = await MP.pool_api(A, sub, method, body or {}, T, 'owner@x.io'); return r.status_code, json.loads(r.body)
    # bad input
    for b, err in [({'name': 'Kymo!', 'url': ISS + '/mcp', 'auth': 'none'}, 'name'), ({'name': 'k', 'url': 'http://x/mcp', 'auth': 'none'}, 'URL'),
                   ({'name': 'k', 'url': ISS + '/mcp', 'auth': 'magic'}, 'sign-in'), ({'name': 'k', 'url': 'https://tok.example/mcp', 'auth': 'token'}, 'paste the token')]:
        c, r = await api('POST', '/_/mcp', b); assert c == 400 and err in r['error'], (b, r)
    # token server with a custom header: connects and lists tools; the token is stored encrypted and never returned
    c, r = await api('POST', '/_/mcp', {'name': 'tok', 'url': 'https://tok.example/mcp', 'auth': 'token', 'header': 'X-API-Key', 'token': 'k-123'})
    assert c == 201 and r['server']['status'] == 'ready' and r['server']['tools'][0]['name'] == 'atlas_chart' and r['server']['hint'] == '…-123', r
    tok_id = r['server']['id']; assert 'k-123' not in json.dumps(r)
    c, r = await api('PUT', f'/_/mcp/{tok_id}', {'token': 'wrong'}); assert r['server']['status'] == 'needs_auth', r
    c, r = await api('PUT', f'/_/mcp/{tok_id}', {'token': 'k-123'}); assert r['server']['status'] == 'ready'
    c, r = await api('POST', '/_/mcp', {'name': 'tok', 'url': 'https://tok.example/mcp', 'auth': 'none'}); assert c == 400 and 'name' in r['error']
    # OAuth: discovery + registration, then the browser sign-in with PKCE; the callback stores tokens and connects
    c, r = await api('POST', '/_/mcp', {'name': 'kymo', 'url': ISS + '/mcp', 'auth': 'oauth'}); assert c == 201 and r['server']['status'] == 'needs_auth'
    oid, q = r['server']['id'], dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r['authorize_url']).query))
    assert r['authorize_url'].startswith(ISS + '/oauth/authorize?') and q['client_id'] == 'cid-1' and q['code_challenge_method'] == 'S256' and q['resource'] == ISS + '/mcp' and q['scope'] == 'mcp', q
    codes['c1'] = q['code_challenge']
    r = await MP.callback(A, Req({'code': 'c1', 'state': 'bad'})); assert r.status_code == 400
    r = await MP.callback(A, Req({'code': 'c1', 'state': q['state']})); assert r.status_code == 200 and b'kymo connected' in r.body, r.body
    r = await MP.callback(A, Req({'code': 'c1', 'state': q['state']})); assert r.status_code == 400  # one use
    c, r = await api('GET', '/_/mcp'); k = next(s for s in r['servers'] if s['id'] == oid); assert k['status'] == 'ready' and k['signed_in'] and k['tools'], k
    c, r = await api('GET', '/_/mcp', T='t2'); assert r['servers'] == []  # another workspace sees nothing
    # an agent's servers -> per-turn config; an expired token is refreshed first
    ids = await MP.agent_ids(A, [oid, tok_id], 't1')
    try: await MP.agent_ids(A, [oid], 't2'); raise AssertionError('other workspace')
    except MP.McpError: pass
    cfg = await MP.session_servers(A, 't1', ids)
    assert cfg == {'kymo': {'url': ISS + '/mcp', 'headers': {'Authorization': 'Bearer a1'}}, 'tok': {'url': 'https://tok.example/mcp', 'headers': {'X-API-Key': 'k-123'}}}, cfg
    await A.db.mcp_servers.update_one({'id': oid}, {'$set': {'oauth.expires_at': MP.now_ms() - 1}})
    cfg = await MP.session_servers(A, 't1', [oid]); assert cfg['kymo']['headers'] == {'Authorization': 'Bearer a2'}, cfg
    await A.db.mcp_servers.update_one({'id': oid}, {'$set': {'oauth.expires_at': MP.now_ms() - 1, 'oauth.refresh_enc': 'enc:revoked'}})
    assert await MP.session_servers(A, 't1', [oid]) == {}
    d = await A.db.mcp_servers.find_one({'id': oid}); assert d['status'] == 'needs_auth' and 'sign in again' in d['error']
    c, r = await api('POST', f'/_/mcp/{oid}/auth'); assert c == 200 and 'state=' in r['authorize_url']  # sign in again
    n = issued['reg']; c, r = await api('POST', f'/_/mcp/{oid}/auth'); assert issued['reg'] == n  # registered with the logo: not redone
    await A.db.mcp_servers.update_one({'id': oid}, {'$unset': {'oauth.reg': ''}})  # a registration from before logos
    c, r = await api('POST', f'/_/mcp/{oid}/auth'); assert issued['reg'] == n + 1 and (await A.db.mcp_servers.find_one({'id': oid}))['oauth']['reg'] == 2
    # delete removes it from the agents that used it
    await A.db.staff_wiring.insert_one({'tenant_id': 't1', 'staff': 'max', 'brain': {'ref': 'b1', 'mcp': [oid, tok_id]}})
    c, r = await api('GET', '/_/mcp'); assert next(s for s in r['servers'] if s['id'] == oid)['agents'] == ['max']
    c, r = await api('DELETE', f'/_/mcp/{oid}'); assert c == 200
    assert (await A.db.staff_wiring.find_one({'staff': 'max'}))['brain']['mcp'] == [tok_id]
    # client ID metadata documents: the published document, sign-in without registering, an older registration moved over once
    doc = MP.client_document(A)
    assert doc['client_id'] == 'https://palverse.io/api/mcp/client.json' and doc['client_name'] == 'Palverse' and doc['redirect_uris'] == ['https://palverse.io/api/mcp/callback'], doc
    assert doc['token_endpoint_auth_method'] == 'none' and doc['logo_uri'].startswith('https://palverse.io/'), doc
    c, r = await api('POST', '/_/mcp', {'name': 'apps', 'url': C2 + '/mcp', 'auth': 'oauth'}); assert c == 201, r
    cid, q = r['server']['id'], dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r['authorize_url']).query))
    assert q['client_id'] == doc['client_id'] and r['authorize_url'].startswith(C2 + '/authorize?'), q
    codes['c2'] = q['code_challenge']
    r = await MP.callback(A, Req({'code': 'c2', 'state': q['state']})); assert r.status_code == 200, r.body
    c, r = await api('GET', '/_/mcp'); k = next(s for s in r['servers'] if s['id'] == cid); assert k['status'] == 'ready' and k['tools'][0]['name'] == 'apps', k
    await A.db.mcp_servers.update_one({'id': cid}, {'$set': {'oauth.client_id': 'old-dcr', 'oauth.client_secret_enc': 'enc:sec'}, '$unset': {'oauth.cimd_checked': ''}})
    c, r = await api('POST', f'/_/mcp/{cid}/auth'); q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r['authorize_url']).query))
    o = (await A.db.mcp_servers.find_one({'id': cid}))['oauth']
    assert q['client_id'] == doc['client_id'] and o['client_id'] == doc['client_id'] and 'client_secret_enc' not in o and o.get('access_enc'), o  # moved; still signed in meanwhile
    print('mcp_pool_test ok')

asyncio.run(main())
