"""Computers (devices.py): pair with a one-time code, the computer's token, an agent's action queued and run through the
desktop agent protocol (desktop-agent/PROTOCOL.md), roles, offline / paused / removed, the log. In-memory Mongo.
Run: PV_SRV=api-py python api-py/tests/devices_test.py"""
import asyncio, json, os, sys, tempfile, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import devices as DV
import staff_wiring as SW

DV.POLL_S = 1


class Resp:
    def __init__(s, code, o=None): s.status_code, s.body = code, json.dumps(o or {}).encode()


class Req:
    def __init__(s, body=None, token=None):
        s._b = json.dumps(body).encode() if body is not None else b''
        s.headers = {'authorization': 'Bearer ' + token} if token else {}
    async def stream(s): yield s._b


async def jbody(req, lim=8192):
    b = b''.join([c async for c in req.stream()])
    try: return json.loads(b)
    except Exception: return None


def body(r): return json.loads(r.body)


async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], BASE='https://palverse.io', J=Resp, send=lambda c, b=b'', h=None: Resp(c), jbody=jbody,
                              BOTS=[{'id': 'mia', 'staffList': [{'name': 'Mia'}]}], BOT_T={'mia': 't1'},
                              OWNER_EMAIL='ada@t1.test', ORIGINS=('https://palverse.io',))
    own = lambda sub, m, b=None: DV.owner_api(A, sub, m, b or {}, 't1', 'mia', 'ada@t1.test')
    settings = lambda sub, method='GET': SW.api(A, Req(), SW.BASE + '/mia' + sub, method, 'ada@t1.test', 't1', 'owner')
    assert body(await settings(''))['brain'] is None
    pairing = body(await settings('/computers', 'POST'))
    assert await A.db.staff_wiring.find_one({'staff': 'mia'}) is None
    code = pairing['code']
    assert len(code) == 8 and pairing['linux_download'].endswith('/palverse-agent-linux.tar.gz')
    ws = body(await DV.owner_api(A, '/computers', 'POST', {}, 't1', None, 'ada@t1.test'))  # ☰ menu → Computers: no agent yet
    assert (await A.db.device_pair_codes.find_one({'code': ws['code']}))['agents'] == []
    assert 'log' not in body(await DV.owner_api(A, '/computers', 'GET', {}, 't1', None, 'ada@t1.test'))
    await A.db.device_pair_codes.delete_one({'code': ws['code']})
    assert 'windows_cli' not in pairing['apps']  # offered only when this server has the script
    with tempfile.TemporaryDirectory() as root:
        os.mkdir(root + '/assets'); open(root + '/assets/palverse-agent.ps1', 'w').close()
        assert DV.downloads(types.SimpleNamespace(ROOT=root, BASE=A.BASE)) == {'windows_cli': 'https://palverse.io/download/palverse-agent.ps1'}
    assert (await DV.device_api(A, Req({'code': 'WRONG123', 'name': 'x'}), '/api/device/pair', 'POST')).status_code == 400
    r = body(await DV.device_api(A, Req({'code': code.lower(), 'name': "Sam's MacBook", 'os': 'macOS-15', 'version': '0.1.0'}), '/api/device/pair', 'POST'))
    tok, dev = r['token'], r['device']
    assert tok.startswith('pvd_') and dev['agents'] == ['mia'] and not dev['online'] and dev['id'] == pairing['device']
    hello = await DV.device_api(A, Req({}, token=tok), '/api/device/hello', 'POST')
    assert body(hello)['device']['online']
    assert body(hello)['device']['root'] is False
    hello = await DV.device_api(A, Req({'root': True}, token=tok), '/api/device/hello', 'POST')
    assert body(hello)['device']['root'] is True  # a Linux service installed with --root
    hello = await DV.device_api(A, Req({'root': 'yes'}, token=tok), '/api/device/hello', 'POST')
    assert body(hello)['device']['root'] is False  # only a real true counts
    req = Req({'user': 'deploy\nx'}, token=tok); req.headers['x-forwarded-for'] = '198.51.100.9, 203.0.113.7'  # a forged first entry
    dev = body(await DV.device_api(A, req, '/api/device/hello', 'POST'))['device']
    assert dev['user'] == 'deployx' and dev['ip'] == '203.0.113.7'  # who the agent runs as, and the address our proxy saw (not the forged one)
    os.environ['PV_TRUSTED_PROXIES'] = '2'; req.headers['x-forwarded-for'] = '198.51.100.9, 203.0.113.8, 10.0.0.1'  # two proxies
    assert DV.client_ip(req) == '203.0.113.8'; del os.environ['PV_TRUSTED_PROXIES']
    req = Req(token=tok); req.headers['x-forwarded-for'] = '203.0.113.20'  # a poll alone (no hello) keeps the address current
    await DV.device_api(A, req, '/api/device/jobs/none', 'POST')
    assert (await A.db.devices.find_one({}))['ip'] == '203.0.113.20'
    assert tok not in json.dumps(await A.db.devices.find_one({}), default=str)  # only the hash is stored
    assert (await DV.device_api(A, Req({'code': code}), '/api/device/pair', 'POST')).status_code == 400  # one use
    assert (await DV.device_api(A, Req(token='pvd_nope'), '/api/device/next', 'GET')).status_code == 401

    tok_ = lambda role: {'tenant_id': 't1', 'staff': 'mia', 'chat': {'by': 'Ada', 'role': role}}
    ag = lambda m, sub='', b=None, role='owner': DV.agent_api(A, Req(b), '/api/agent/desktop' + sub, m, tok_(role))
    assert [c['id'] for c in body(await ag('GET'))['computers']] == [dev['id']]
    assert (await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'run', 'args': {'command': 'ls'}}, 'member')).status_code == 403
    assert (await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'format-disk'})).status_code == 400

    async def computer(status='done', result=None):  # the desktop agent: take the next job and answer it
        j = body(await DV.device_api(A, Req(token=tok), '/api/device/next', 'GET'))['job']
        await DV.device_api(A, Req({'status': status, 'result': result, 'error': None if status == 'done' else 'the person denied it'}, tok), f"/api/device/jobs/{j['id']}", 'POST')
        return j
    for raw, shown in [('rdp', 'rdp'), ('console', 'console'), ('disconnected', 'disconnected'), ('invalid', None)]:
        hello = await DV.device_api(A, Req({'service': 'desktop', 'desktop_session': raw}, token=tok), '/api/device/hello', 'POST')
        assert body(hello)['device']['desktop_session'] == shown
        assert body(await settings('/computers'))['computers'][0]['desktop_session'] == shown

    # An owner opens a viewer, then explicitly switches from watching to controlling.
    async def viewer(kind, role='owner', tenant='t1', session='a'*32, **args):
        req = Req(dict(kind=kind, session=session, **args))
        req.headers['content-type'] = 'application/json'
        return await SW.api(A, req, SW.BASE + '/_/computers/' + dev['id'] + '/viewer', 'POST', A.OWNER_EMAIL, tenant, role)
    assert body(await settings('/computers'))['can_view']
    assert (await viewer('start', role='admin')).status_code == 403
    assert (await viewer('start', role='member')).status_code == 403
    assert (await viewer('start', tenant='t2')).status_code == 409
    await DV.device_api(A, Req({'service': 'desktop', 'rtc_video': True}, token=tok), '/api/device/hello', 'POST')
    assert body(await viewer('start'))['video'] is True
    assert (await viewer('start', session='b'*32)).status_code == 409
    assert (await viewer('frame', session='b'*32)).status_code == 409
    assert (await viewer('control')).status_code == 409
    assert (await viewer('run', command='ls')).status_code == 400
    screen = {'data': 'image', 'width': 1280, 'height': 768}
    res, job = await asyncio.gather(viewer('frame'), computer(result=screen))
    assert job['kind'] == 'screenshot' and body(res)['width'] == 1280
    assert (await viewer('click', x=55, y=55)).status_code == 409
    offer = 'v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\na=recvonly\r\n'
    assert (await viewer('offer', role='admin', sdp=offer)).status_code == 403
    assert (await viewer('offer', sdp=offer.replace('video', 'audio'))).status_code == 400
    assert (await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'viewer_video'})).status_code == 400
    res, video = await asyncio.gather(viewer('offer', sdp=offer), computer(result={'sdp':'answer'}))
    assert body(res)['sdp'] == 'answer' and video['kind'] == 'viewer_video'
    assert video['args']['width'] == screen['width']
    async def lease(ident):
        return await DV.device_api(A, Req({'id': ident}, token=tok), '/api/device/video', 'POST')
    assert (await lease(video['id'])).status_code == 200
    assert (await lease('dj_000000000000')).status_code == 409
    assert (await viewer('keep', session='b'*32)).status_code == 409
    assert (await viewer('keep')).status_code == 200
    assert (await viewer('click', x=55, y=55)).status_code == 409
    assert (await viewer('control')).status_code == 200
    assert (await viewer('move', x=1280, y=1)).status_code == 400
    for kind, args in [('click', dict(x=123, y=45, button='right', double=False)),
                       ('drag', dict(x=1, y=2, x2=30, y2=40)), ('scroll', dict(x=1, y=2, dx=0, dy=-2)),
                       ('key', dict(keys='cmd+shift+t')), ('type', dict(text='Test input'))]:
        res, job = await asyncio.gather(viewer(kind, **args), computer())
        assert res.status_code == 200 and job['kind'] == kind and job['args'] == args
    assert (await viewer('fallback')).status_code == 200
    assert (await lease(video['id'])).status_code == 409
    assert (await viewer('keep')).status_code == 409
    assert (await viewer('view')).status_code == 200
    assert (await viewer('type', text='blocked')).status_code == 409
    res, _ = await asyncio.gather(viewer('frame'), computer('denied'))
    assert res.status_code == 409
    assert (await viewer('frame')).status_code == 409  # denial ends the lease
    assert (await viewer('start')).status_code == 200
    pending = asyncio.create_task(viewer('frame'))
    await asyncio.sleep(.02)
    assert (await viewer('close')).status_code == 200
    assert (await pending).status_code == 409
    assert (await viewer('frame')).status_code == 409
    assert not await DV.jobs(A).find_one({'viewer': {'$exists': True}})
    assert (await viewer('start')).status_code == 200
    await own('/computers/' + dev['id'], 'PUT', {'paused': True})
    assert (await viewer('frame')).status_code == 409
    await own('/computers/' + dev['id'], 'PUT', {'paused': False})
    assert (await viewer('frame')).status_code == 409


    t = asyncio.create_task(computer(result={'exit': 0, 'stdout': 'report.pdf\n'}))
    r = body(await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'run', 'args': {'command': 'ls'}, 'wait': 10}))
    j = await t
    assert j['kind'] == 'run' and j['summary'] == 'run: ls' and j['staff_name'] == 'Mia'
    assert r['job']['status'] == 'done' and r['job']['result']['stdout'] == 'report.pdf\n'
    t = asyncio.create_task(computer('denied'))
    r = body(await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'screenshot', 'wait': 10}, 'automation')); await t
    assert r['job']['status'] == 'denied'
    t = asyncio.create_task(computer(result={'path': '/x', 'size': 3}))
    r = body(await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'write', 'args': {'path': 'a.txt', 'data': 'YWJj'}, 'wait': 10})); await t
    assert 'data' not in (await A.db.device_jobs.find_one({'id': r['job']['id']}))['args']  # file bytes are not kept in the log
    assert (await DV.device_api(A, Req(token=tok), '/api/device/next', 'GET')).status_code == 204  # nothing waiting
    t = asyncio.create_task(computer(result={'clicked': [10, 20]}))
    r = body(await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'click', 'args': {'x': 10, 'y': 20, 'double': True}, 'wait': 10})); j = await t
    assert j['summary'] == 'double-click at (10, 20)' and r['job']['status'] == 'done'
    assert DV.summary('type', {'text': 'xin chào'}) == 'type “xin chào”' and DV.summary('key', {'keys': 'cmd+c'}) == 'press cmd+c'

    # Computers → Screenshot / CLI: the owner's own actions, queued and then polled (no request held open)
    async def act(method, job='', b=None, role='owner', ctype='application/json'):
        req = Req(b); req.headers['content-type'] = ctype
        return await SW.api(A, req, SW.BASE + f"/_/computers/{dev['id']}/action" + (f'/{job}' if job else ''), method, A.OWNER_EMAIL, 't1', role)
    assert (await act('POST', b={'kind': 'screenshot'}, role='admin')).status_code == 403
    assert (await act('POST', b={'kind': 'run', 'command': ' '})).status_code == 400
    assert (await act('POST', b={'kind': 'format'})).status_code == 400
    queued = body(await act('POST', b={'kind': 'run', 'command': 'uptime', 'timeout': 999}))
    assert queued['shell'] == 'zsh' and queued['job']['status'] == 'queued'
    j = await computer(result={'exit': 0, 'stdout': 'up 3 days\n', 'cwd': '/Users/ada/Palverse'})
    assert j['kind'] == 'run' and j['args'] == {'command': 'uptime', 'timeout': 300} and j['summary'] == 'Owner · zsh: uptime'
    done = body(await act('GET', j['id']))['job']
    assert done['status'] == 'done' and done['result']['stdout'] == 'up 3 days\n'
    assert body(await act('GET', j['id']))['job']['result'] is None  # the output is handed over once, not kept
    assert 'args' not in await A.db.device_jobs.find_one({'id': j['id']})
    t = asyncio.create_task(computer(result={'data': 'cG5n', 'width': 2, 'height': 1}))
    shot = body(await act('POST', b={'kind': 'screenshot'}))['job']; await t
    assert body(await act('GET', shot['id']))['job']['result']['data'] == 'cG5n'
    assert 'result' not in await A.db.device_jobs.find_one({'id': shot['id']})
    script = DV.powershell_command('Get-Date')
    assert script.startswith('powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand ')
    import base64; assert '& {\nGet-Date\n} 2>&1' in base64.b64decode(script.split()[-1]).decode('utf-16-le')
    # The console switches (tenant_admin.COMPUTERS): off by default; each one gates its own action
    assert SW.computer_features({'computers': {}}) == {'desktop': False, 'cli': False}
    assert SW.computer_features(None) == {'desktop': True, 'cli': True}  # no console (a bare test app)
    deny = lambda b, f: DV.owner_action(A, Req(b), 'POST', 't1', A.OWNER_EMAIL, dev['id'], None, f)
    assert (await deny({'kind': 'run', 'command': 'ls'}, {'desktop': True, 'cli': False})).status_code == 403
    assert (await deny({'kind': 'screenshot'}, {'desktop': False, 'cli': True})).status_code == 403
    listed = body(await DV.owner_api(A, '/computers', 'GET', {}, 't1', None, A.OWNER_EMAIL, can_view=True, features={'desktop': False, 'cli': True}))
    assert listed['can_view'] is False and listed['can_cli'] is True
    import tenant_admin as TADM
    assert TADM.effective(None, True)['computers'] == {'desktop': False, 'cli': False}  # our own workspaces too
    assert TADM.clean({'computers': {'cli': 1, 'other': True}}) == {'computers': {'cli': True}}

    log = body(await own('/computers', 'GET'))
    assert [x['status'] for x in log['log']] == ['done', 'done', 'denied', 'done'] and log['computers'][0]['online']
    other = body(await DV.owner_api(A, '/computers', 'GET', {}, 't1', 'mia', 'bo@t1.test'))
    assert 'log' not in other and other['computers']  # the job log is for the Palverse admin only
    request = {'kind':'run', 'command':'pwd', 'terminal':'a'*32}
    assert (await act('POST', b=request)).status_code == 409  # older agent
    hello = await DV.device_api(A, Req({'service':'headless', 'os':'Linux', 'mode':'auto', 'terminal_sessions':True}, token=tok), '/api/device/hello', 'POST')
    assert body(hello)['device']['terminal_sessions']
    assert (await act('POST', b=request, role='admin')).status_code == 403
    assert (await act('POST', b={**request, 'terminal':'invalid'})).status_code == 400
    for resume in [False, True]:
        queued = body(await act('POST', b={**request, 'resume':resume}))['job']
        pending = asyncio.create_task(act('GET', queued['id']))
        await asyncio.sleep(.01)
        j = await computer(result={'exit':0, 'next_cwd':'/tmp'})
        assert j['terminal_resume'] == resume and j['args']['command'] == 'pwd'
        if not resume: sid = j['terminal']
        assert sid == j['terminal'] and sid != request['terminal']
        assert body(await pending)['job']['result']['next_cwd'] == '/tmp'
    await own(f'/computers/{dev["id"]}', 'PUT', {'paused': True})
    assert body(await DV.device_api(A, Req(token=tok), '/api/device/next', 'GET'))['end_terminals']
    assert (await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'info'})).status_code == 409
    await own(f'/computers/{dev["id"]}', 'PUT', {'paused': False, 'allow': False})
    assert body(await ag('GET'))['computers'] == []  # no longer allowed for this agent
    await own(f'/computers/{dev["id"]}', 'PUT', {'allow': True})
    await A.db.devices.update_one({'id': dev['id']}, {'$set': {'last_seen': 0}})
    assert (await ag('POST', '/jobs', {'device': dev['id'], 'kind': 'info'})).status_code == 409  # offline
    assert (await own(f'/computers/{dev["id"]}', 'DELETE')).status_code == 200
    assert (await DV.device_api(A, Req(token=tok), '/api/device/hello', 'POST')).status_code == 401  # the token stops working
    code = body(await own('/computers', 'POST'))['code']
    paired = body(await DV.device_api(A, Req({'code': code, 'name': 'Remote Chrome'}), '/api/device/pair', 'POST'))
    tok, dev = paired['token'], paired['device']
    browser_job = {'device': dev['id'], 'kind': 'chrome_fetch',
                   'args': {'url': 'https://example.com/', 'screenshot': True}, 'wait': 10}
    await DV.device_api(A, Req({}, token=tok), '/api/device/hello', 'POST')
    assert (await ag('POST', '/jobs', browser_job)).status_code == 409  # ordinary devices cannot take browser jobs
    hello = await DV.device_api(A, Req({'service': 'remote-chrome', 'mode': 'auto'}, token=tok), '/api/device/hello', 'POST')
    assert body(hello)['device']['service'] == 'remote-chrome'
    assert (await ag('POST', '/jobs', {**browser_job, 'kind': 'run'})).status_code == 409
    assert (await ag('POST', '/jobs', browser_job, 'member')).status_code == 403
    for url in ('file:///etc/passwd', 'https://user:secret@example.com/', 'https://example.com:8443/'):
        assert (await ag('POST', '/jobs', {**browser_job, 'args': {'url': url}})).status_code == 400
    expected = {'title': 'Example Domain', 'text': 'Example Domain', 'data': 'cG5n'}
    t = asyncio.create_task(computer(result=expected))
    r = body(await ag('POST', '/jobs', browser_job))
    queued = await t
    assert queued['kind'] == 'chrome_fetch' and queued['args']['screenshot']
    assert r['job']['result'] == expected
    assert 'data' not in (await A.db.device_jobs.find_one({'id': r['job']['id']}))['result']
    print('devices_test ok')

def test_terminal_directories():
    import subprocess, tempfile, shutil
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        folder = base / "agent's files"
        folder.mkdir()
        for shell in ('sh', 'zsh'):
            if not shutil.which(shell): continue
            def run(command, cwd=''):
                script = DV.terminal_command(command, shell, cwd, '__marker__')
                p = subprocess.run([shell, '-c', script], cwd=base, capture_output=True, text=True)
                return DV.terminal_result(dict(stdout=p.stdout, exit=p.returncode, cwd=str(base)), '__marker__')
            first = run('cd "agent\'s files"')
            assert first['next_cwd'] == str(folder) and first['stdout'] == '', first
            second = run('pwd', first['next_cwd'])
            assert second['stdout'] == str(folder) + '\n', second
            failed = run('cd nonexistent', second['next_cwd'])
            assert failed['exit'] != 0 and failed['next_cwd'] == str(folder)
            assert run('cd ..', failed['next_cwd'])['next_cwd'] == str(base)
            assert run('printf hello; false')['stdout'] == 'hello'
            assert run('printf hello; false')['exit'] == 1
            assert run('echo unexpected', str(base / 'missing'))['stdout'] == ''


test_terminal_directories()
asyncio.run(main())
