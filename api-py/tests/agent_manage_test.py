"""Agent self-service (agent_manage.py): keys pasted in a chat are cut out; credentials go through one-time secure links
(never stored with the link, single use, a wrong key can be retried); only an owner/admin's chat may change tools or MCP
servers; Shell is never self-granted; only the Business Owner agent manages the team. In-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/agent_manage_test.py"""
import asyncio, json, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import agent_manage as AM, mcp_pool as MP


class Resp:
    def __init__(s, code, body, h=None): s.status_code, s.body, s.headers = code, body if isinstance(body, bytes) else json.dumps(body).encode(), h or {}


class Req:
    def __init__(s, body=b'', headers=None): s._b, s.headers = body if isinstance(body, bytes) else json.dumps(body).encode(), headers or {}
    async def stream(s): yield s._b


async def jbody(req, lim=8192):
    b = b''.join([c async for c in req.stream()])
    try: return json.loads(b)
    except Exception: return None


def app():
    db = AsyncMongoMockClient()['t']
    return types.SimpleNamespace(db=db, BASE='https://palverse.io', J=lambda c, o: Resp(c, o), send=lambda c, b=b'', h=None: Resp(c, b, h), jbody=jbody,
                                 enc_key=lambda s: 'enc:' + s, dec_key=lambda s: s[4:],
                                 BOTS=[{'id': 'alex-t1', 'default': True, 'staffList': [{'name': 'Alex'}]}, {'id': 'mia', 'staffList': [{'name': 'Mia'}]}],
                                 BOT_T={'alex-t1': 't1', 'mia': 't1'})


def tok(staff='mia', role='owner'):
    return {'tenant_id': 't1', 'staff': staff, 'chat': {'wid': 'sw_1', 'chat_id': '42', 'by': 'Ada', 'role': role, 'email': 'ada@t1.test'}}


def test_redact():
    for s in ('my key sk-ant-api03-abcdefghijklmnopqrstuvwx', 'token: 123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw1',
              'pat1234567890abcd.' + 'a' * 64, 'password = hunter2hunter', 'AIza' + 'B' * 35, 'mật khẩu: abc12345'):
        t, n = AM.redact(s)
        assert n == 1 and '[secret removed]' in t, s
    assert AM.redact('please connect Airtable for me tomorrow at 9') == ('please connect Airtable for me tomorrow at 9', 0)


async def test_secure_link_mcp():
    A = app()
    import staff_wiring as SW
    await SW.W(A).insert_one({'id': 'sw_1', 'tenant_id': 't1', 'staff': 'mia',
                               'channel': {'type': 'telegram_bot', 'bot_username': 'mia_test_bot'}})
    s = {'id': 'mcp_aaaaaaaaaaaa', 'tenant_id': 't1', 'name': 'kymo', 'url': 'https://tok.example/mcp', 'auth': 'token', 'header': 'Authorization', 'status': 'needs_auth'}
    await MP.coll(A).insert_one(dict(s))
    async def check(A2, srv):
        ok = srv.get('secret_enc') == 'enc:good-key-123456'
        return {**srv, 'status': 'ready' if ok else 'needs_auth', 'error': None if ok else 'the server refused the credentials', 'tools': [{'name': 'x'}] if ok else []}
    MP.check = check
    told = []
    async def tell(A2, d, text): told.append(text)
    AM.tell_chat = tell
    link = await AM.new_link(A, tok(), 'mcp', s['id'], 'kymo')
    assert link['url'].startswith('https://palverse.io/api/secret/pvk_') and link['expires_in_min'] == 30
    path = link['url'][len('https://palverse.io'):]
    rec = await AM.links(A).find_one({'id': link['id']})
    assert 'pvk_' not in json.dumps(rec, default=str) and rec['status'] == 'pending'  # only the hash of the link is stored
    r = await AM.secret_page(A, Req(), path, 'GET')
    assert r.status_code == 200 and b'type="password"' in r.body and r.headers['cache-control'].startswith('no-store')
    r = await AM.secret_page(A, Req(b'token=wrong-key-999999'), path, 'POST')  # a wrong key: the page asks again
    assert r.status_code == 400 and b'refused' in r.body
    assert (await AM.links(A).find_one({'id': link['id']}))['status'] == 'pending'
    r = await AM.secret_page(A, Req(b'token=good-key-123456'), path, 'POST')
    assert r.status_code == 200 and b'kymo connected' in r.body, r.body
    assert b'href="https://t.me/mia_test_bot">Back to Telegram</a>' in r.body
    assert r.headers['referrer-policy'] == 'no-referrer'
    r = await AM.secret_page(A, Req(), path, 'GET')
    assert b'https://t.me/mia_test_bot' in r.body and b'<form' not in r.body
    await AM.links(A).update_one({'id': link['id']}, {'$unset': {'telegram_bot': ''}})
    r = await AM.secret_page(A, Req(), path, 'GET')
    assert b'https://t.me/mia_test_bot' in r.body  # an already-used link created before the button
    await SW.W(A).update_one({'id': 'sw_1'}, {'$set': {'channel.bot_username': 'bad/bot?start=unsafe'}})
    r = await AM.secret_page(A, Req(), path, 'GET')
    assert b'go back to the chat' in r.body and b't.me' not in r.body
    rec = await AM.links(A).find_one({'id': link['id']})
    assert rec['status'] == 'done' and 'good-key' not in json.dumps(rec, default=str)  # the record never holds the key
    assert told and 'good-key' not in told[0] and 'kymo connected' in told[0]
    assert (await AM.secret_page(A, Req(b'token=x'), path, 'POST')).status_code == 404  # one use
    v = json.loads((await AM.manage_api(A, Req(), f'/api/agent/manage/links/{link["id"]}', 'GET', tok('mia', 'member'))).body)
    assert v['status'] == 'done' and 'good-key' not in json.dumps(v)


async def test_roles_and_shell():
    A = app()
    calls = []
    async def wiring(A2, T, staff, sub, method, body, who): calls.append((staff, sub, body, who)); return {'brain': {'tools': body.get('tools'), 'mcp': body.get('ids')}}
    AM.wiring = wiring
    r = await AM.manage_api(A, Req({'add': ['airtable']}), '/api/agent/manage/tools', 'PUT', tok(role='member'))
    assert r.status_code == 403 and not calls
    r = await AM.manage_api(A, Req({'add': ['shell']}), '/api/agent/manage/tools', 'PUT', tok())
    assert r.status_code == 400 and 'always on' in json.loads(r.body)['error'] and not calls  # Shell is always on
    r = await AM.manage_api(A, Req({'add': ['agent-tools']}), '/api/agent/manage/tools', 'PUT', tok())
    assert r.status_code == 400
    r = await AM.manage_api(A, Req({'add': ['airtable']}), '/api/agent/manage/tools', 'PUT', tok())
    assert r.status_code == 200 and calls[-1] == ('mia', '/tools', {'tools': ['airtable']}, 'ada@t1.test')
    # an MCP server with a token: created without it, attached, and a secure link for the token
    async def pool_api(A2, sub, method, body, T, who):
        assert 'token' not in body and body['later'] and who == 'ada@t1.test'
        return Resp(201, {'server': {'id': 'mcp_bbbbbbbbbbbb', 'name': body['name'], 'url': body['url'], 'auth': body['auth'], 'status': 'needs_auth', 'error': 'waiting', 'tools': []}})
    MP.pool_api = pool_api
    r = await AM.manage_api(A, Req({'name': 'kymo', 'url': 'https://k.example/mcp', 'auth': 'token', 'token': 'leak'}), '/api/agent/manage/mcp', 'POST', tok())
    j = json.loads(r.body)
    assert r.status_code == 201 and j['attached'] == ['mcp_bbbbbbbbbbbb'] and j['secure_link']['url'].startswith('https://palverse.io/api/secret/')
    assert 'leak' not in r.body.decode()
    r = await AM.manage_api(A, Req(), '/api/agent/manage/connect/airtable', 'POST', tok())
    assert r.status_code == 201 and json.loads(r.body)['url'].startswith('https://palverse.io/api/secret/')
    assert (await AM.manage_api(A, Req(), '/api/agent/manage/connect/shell', 'POST', tok())).status_code == 400


async def test_workspace_skills():
    A = app()
    import staff_wiring as SW, remote_agents as RAG
    await SW.W(A).insert_one({'id': 'sw_1', 'tenant_id': 't1', 'staff': 'mia', 'brain': {'tools': ['email']}})
    await SW.W(A).insert_one({'id': 'sw_2', 'tenant_id': 't1', 'staff': 'alex-t1', 'brain': {'tools': ['ws-report']}})
    host, calls = {'ws-report': None}, []
    async def remote(A2, method, path, body=None, timeout=60):
        host_calls.append((method, path, body))
        if method == 'POST': return 200, {'id': 'ws-report', 'name': 'report', 'label': 'Report', 'version': 'abc', 'updated': False}
        if method == 'DELETE': return 200, {'ok': True}
        return 200, {'skills': [{'id': 'ws-report', 'name': 'report', 'label': 'Report', 'summary': 's', 'workspace': True}], 'invalid': {}}
    host_calls = []
    RAG.remote = remote
    async def tperm(A2, T): return None
    SW.tperm = tperm
    async def wiring(A2, T, staff, sub, method, body, who): calls.append((staff, sub, body, who)); return {'brain': {'tools': body.get('tools')}}
    AM.wiring = wiring
    url = '/api/agent/manage/skills'
    assert (await AM.manage_api(A, Req({'path': 'skills/report'}), url, 'POST', tok(role='member'))).status_code == 403 and not host_calls
    assert (await AM.manage_api(A, Req({'path': '../other/skills'}), url, 'POST', tok())).status_code == 400 and not host_calls
    r = await AM.manage_api(A, Req({'path': 'skills/report'}), url, 'POST', tok())
    j = json.loads(r.body)
    assert r.status_code == 201 and j['skill']['id'] == 'ws-report' and j['tools'] == ['email', 'ws-report'], j
    assert host_calls[-1] == ('POST', '/tenant/t1/skills', {'tenant': 't1', 'staff': 'mia', 'path': 'skills/report'})
    assert calls[-1] == ('mia', '/tools', {'tools': ['email', 'ws-report']}, 'ada@t1.test')
    assert (await AM.skill_log(A).find_one({'tenant_id': 't1', 'name': 'report'}))['by'] == 'ada@t1.test'
    j = json.loads((await AM.manage_api(A, Req(), url, 'GET', tok(role='member'))).body)  # anyone may list them
    assert j['skills'][0]['id'] == 'ws-report' and j['skills'][0]['agents'] == ['alex-t1'] and j['skills'][0]['by'] == 'ada@t1.test'
    assert (await AM.manage_api(A, Req(), url + '/ws-report', 'DELETE', tok(role='member'))).status_code == 403
    r = await AM.manage_api(A, Req(), url + '/ws-report', 'DELETE', tok())
    assert r.status_code == 200 and json.loads(r.body)['agents'] == ['alex-t1'] and host_calls[-1][:2] == ('DELETE', '/tenant/t1/skills/report')
    assert (await SW.W(A).find_one({'staff': 'alex-t1'}))['brain']['tools'] == []  # taken off every agent
    assert await AM.skill_log(A).find_one({'tenant_id': 't1'}) is None


async def test_github_skills():
    A = app()
    import staff_wiring as SW, remote_agents as RAG
    await SW.W(A).insert_one({'id': 'sw_1', 'tenant_id': 't1', 'staff': 'mia', 'brain': {'tools': []}})
    sha, sent = 'c' * 40, []
    async def remote(A2, method, path, body=None, timeout=60):
        sent.append((method, path, body))
        if body.get('url', '').endswith('/skills'): return 409, {'error': 'That folder holds several skills', 'choices': ['https://github.com/o/r/tree/x/skills/pdf']}
        src = {'github': 'o/r', 'path': 'skills/pdf', 'sha': sha}
        if body.get('review'): return 200, {'id': 'ws-pdf', 'install_name': 'pdf', 'source': src, 'warnings': [], 'commands': [], 'packages': ['pypdf']}
        return 200, {'id': 'ws-pdf', 'name': 'pdf', 'version': 'v1', 'source': src, 'packages': ['pypdf']}
    RAG.remote = remote
    async def tperm(A2, T): return None
    SW.tperm = tperm
    async def wiring(A2, T, staff, sub, method, body, who): return {'brain': {'tools': body.get('tools')}}
    AM.wiring = wiring
    url, link = '/api/agent/manage/skills', 'https://github.com/o/r/tree/main/skills/pdf'
    r = await AM.manage_api(A, Req({'github': link}), url + '/review', 'POST', tok(role='member'))  # anyone may ask for a review
    j = json.loads(r.body)
    assert r.status_code == 200 and j['source']['sha'] == sha and f'--sha {sha}' in j['next'] and j['installed'] is None
    assert sent[-1] == ('POST', '/tenant/t1/skills/github', {'tenant': 't1', 'url': link, 'review': True, 'repo_max_mb': 100})  # System Settings default
    r = await AM.manage_api(A, Req({'github': 'https://github.com/o/r/tree/main/skills'}), url + '/review', 'POST', tok())
    assert r.status_code == 409 and json.loads(r.body)['choices'] == ['https://github.com/o/r/tree/x/skills/pdf']
    assert (await AM.manage_api(A, Req({'github': 'https://evil.example/x'}), url + '/review', 'POST', tok())).status_code == 400
    n = len(sent)
    assert (await AM.manage_api(A, Req({'github': link, 'sha': sha}), url, 'POST', tok(role='member'))).status_code == 403
    assert (await AM.manage_api(A, Req({'github': link}), url, 'POST', tok())).status_code == 400 and len(sent) == n  # needs the reviewed sha
    r = await AM.manage_api(A, Req({'github': link, 'sha': sha}), url, 'POST', tok())
    j = json.loads(r.body)
    assert r.status_code == 201 and j['tools'] == ['ws-pdf'] and j['needs_packages'] == ['pypdf'] and j['source']['sha'] == sha
    assert sent[-1] == ('POST', '/tenant/t1/skills/github', {'tenant': 't1', 'url': link, 'sha': sha, 'repo_max_mb': 100})
    rec = await AM.skill_log(A).find_one({'tenant_id': 't1', 'name': 'pdf'})
    assert rec['source']['github'] == 'o/r' and rec['by'] == 'ada@t1.test'


async def test_skill_packs():
    A = app()
    import staff_wiring as SW, remote_agents as RAG
    await SW.W(A).insert_one({'id': 'sw_1', 'tenant_id': 't1', 'staff': 'mia', 'brain': {'tools': []}})
    await SW.W(A).insert_one({'id': 'sw_2', 'tenant_id': 't1', 'staff': 'alex-t1', 'brain': {'tools': ['ws-ps2', 'email']}})
    sha, sent = 'd' * 40, []
    async def remote(A2, method, path, body=None, timeout=60):
        sent.append((method, path, body))
        if path.endswith('/github') and body.get('review'):
            return 200, {'pack': {'name': 'anim', 'skills': [{'id': 'ws-ps2'}, {'id': 'ws-vox'}], 'setup_candidates': ['kit/setup.sh']}, 'source': {'sha': sha}, 'choices': []}
        if path.endswith('/github'): return 200, {'pack': 'anim', 'skills': ['ws-ps2', 'ws-vox'], 'replaced': [], 'setup_candidates': ['kit/setup.sh'], 'source': {'sha': sha}}
        if path.endswith('/setup') and method == 'POST': return 200, {'pack': 'anim', 'setup': {'state': 'running'}, 'note': 'Setup started.'}
        if path.endswith('/setup'): return 200, {'pack': 'anim', 'setup': {'state': 'done'}, 'log': 'ready'}
        if method == 'DELETE': return 200, {'ok': True, 'skills': ['ws-ps2', 'ws-vox']}
        return 200, {'skills': [], 'invalid': {}, 'packs': []}
    RAG.remote = remote
    async def tperm(A2, T): return None
    SW.tperm = tperm
    async def wiring(A2, T, staff, sub, method, body, who): return {'brain': {'tools': body.get('tools')}}
    AM.wiring = wiring
    url, link = '/api/agent/manage/skills', 'https://github.com/o/anim'
    j = json.loads((await AM.manage_api(A, Req({'github': link}), url + '/review', 'POST', tok(role='member'))).body)
    assert j['pack']['name'] == 'anim' and '--pack' in j['next']
    r = await AM.manage_api(A, Req({'github': link, 'sha': sha, 'pack': True}), url, 'POST', tok())
    j = json.loads(r.body)
    assert r.status_code == 201 and j['tools'] == ['ws-ps2', 'ws-vox'] and 'skill-setup anim' in j['note'], j
    assert sent[-1][2] == {'tenant': 't1', 'url': link, 'sha': sha, 'pack': True, 'repo_max_mb': 100}
    assert (await AM.manage_api(A, Req({'script': 'kit/setup.sh'}), url + '/packs/anim/setup', 'POST', tok(role='member'))).status_code == 403
    r = await AM.manage_api(A, Req({'script': 'kit/setup.sh', 'args': []}), url + '/packs/anim/setup', 'POST', tok())
    assert r.status_code == 200 and json.loads(r.body)['setup']['state'] == 'running'
    assert sent[-1] == ('POST', '/tenant/t1/packs/anim/setup', {'tenant': 't1', 'script': 'kit/setup.sh', 'args': [], 'by': 'ada@t1.test'})
    assert json.loads((await AM.manage_api(A, Req(), url + '/packs/anim/setup', 'GET', tok(role='member'))).body)['setup']['state'] == 'done'
    r = await AM.manage_api(A, Req(), url + '/packs/anim', 'DELETE', tok())
    assert r.status_code == 200 and json.loads(r.body)['agents'] == ['alex-t1']
    assert (await SW.W(A).find_one({'staff': 'alex-t1'}))['brain']['tools'] == ['email']  # its skills taken off every agent
    assert await AM.pack_log(A).find_one({'tenant_id': 't1'}) is None


async def test_team_lead_only():
    A = app()
    assert (await AM.team_api(A, Req(), '/api/agent/team', 'GET', tok('mia'))).status_code == 403  # not the Business Owner
    r = await AM.team_api(A, Req({'name': 'Zed'}), '/api/agent/team', 'POST', tok('alex-t1', 'member'))
    assert r.status_code == 403  # a member cannot add agents
    r = await AM.team_api(A, Req(), '/api/agent/team/mia/telegram', 'POST', tok('alex-t1'))
    j = json.loads(r.body)
    assert r.status_code == 201 and (await AM.links(A).find_one({'id': j['id']}))['kind'] == 'telegram'
    assert (await AM.team_api(A, Req(), '/api/agent/team/other/telegram', 'POST', tok('alex-t1'))).status_code == 404


async def test_password_link():
    """A password the agent must type: any chat member may ask; the agent gets only sec_…; Remote Chrome or the computer types it."""
    A = app()
    told = []
    async def tell(A2, d, text): told.append(text)
    AM.tell_chat = tell
    assert (await AM.manage_api(A, Req({}), '/api/agent/manage/secret', 'POST', tok('mia', 'member'))).status_code == 400  # a label is needed
    r = await AM.manage_api(A, Req({'label': 'Shopee sign-in <b>'}), '/api/agent/manage/secret', 'POST', tok('mia', 'member'))
    j = json.loads(r.body)
    sid, path = j['secret'], j['url'][len('https://palverse.io'):]
    assert r.status_code == 201 and sid == j['id'] and '--secret ' + sid in j['note']
    try: await AM.secret_value(A, 't1', 'mia', sid); assert False
    except AM.ManageError as e: assert e.code == 409  # not entered yet
    page = await AM.secret_page(A, Req(), path, 'GET')
    assert b'Password for Shopee sign-in b' in page.body and b'type="password"' in page.body and b'30 minutes' in page.body
    assert (await AM.secret_page(A, Req(b'value='), path, 'POST')).status_code == 400  # empty: asked again
    r = await AM.secret_page(A, Req(b'value=S3cret%21pass'), path, 'POST')
    assert r.status_code == 200 and b'received' in r.body
    assert told and 'S3cret' not in told[-1] and 'received' in told[-1]
    assert await AM.secret_value(A, 't1', 'mia', sid) == ('S3cret!pass', 'Shopee sign-in b')
    for t, st in (('t1', 'alex-t1'), ('t2', 'mia')):  # another agent or workspace cannot use it
        try: await AM.secret_value(A, t, st, sid); assert False
        except AM.ManageError as e: assert e.code == 404
    v = json.loads((await AM.manage_api(A, Req(), f'/api/agent/manage/links/{sid}', 'GET', tok('mia'))).body)
    assert v['status'] == 'done' and 'S3cret' not in json.dumps(v) and 'value_enc' not in v
    rec = await AM.links(A).find_one({'id': sid})
    left = (rec['expire_at'].replace(tzinfo=AM.datetime.timezone.utc) - AM.utc()).total_seconds()
    assert 25 * 60 < left <= 30 * 60  # deleted (TTL) after 30 minutes, not a day
    # the paired computer: the job holds only the id; the password goes into what /api/device/next hands over
    import devices as DV
    job = {'id': 'dj_000000000001', 'tenant_id': 't1', 'staff': 'mia', 'kind': 'type', 'args': {'secret': sid, 'secret_label': 'x'}}
    await DV.jobs(A).insert_one(dict(job))
    payload = {'id': job['id'], 'kind': 'type', 'args': dict(job['args'])}
    assert await DV.fill_secret(A, job, payload) and payload['args'] == {'text': 'S3cret!pass'}
    assert (await DV.jobs(A).find_one({'id': job['id']}))['args'] == {'secret': sid, 'secret_label': 'x'}  # stored: the id only
    lc = {'id': 'dj_000000000002', 'tenant_id': 't1', 'staff': 'mia', 'kind': 'local_chrome', 'args': {'path': '/x/input', 'body': {'kind': 'type', 'secret': sid}}}
    payload = {'args': lc['args']}
    assert await DV.fill_secret(A, lc, payload) and payload['args']['body'] == {'kind': 'type', 'text': 'S3cret!pass'} and lc['args']['body']['secret'] == sid
    assert DV.summary('type', {'secret': sid, 'secret_label': 'Shopee sign-in'}) == 'type the password for Shopee sign-in'
    await AM.links(A).update_one({'id': sid}, {'$set': {'expire_at': AM.utc(-1)}})
    bad = {**job, 'id': 'dj_000000000003'}; await DV.jobs(A).insert_one(dict(bad))
    assert not await DV.fill_secret(A, bad, {'args': dict(bad['args'])})  # expired: the job fails instead of typing
    assert (await DV.jobs(A).find_one({'id': bad['id']}))['status'] == 'failed'


async def main():
    test_redact()
    await test_secure_link_mcp()
    await test_roles_and_shell()
    await test_team_lead_only()
    await test_password_link()
    await test_workspace_skills()
    await test_github_skills()
    await test_skill_packs()
    print('agent_manage_test ok')

asyncio.run(main())
