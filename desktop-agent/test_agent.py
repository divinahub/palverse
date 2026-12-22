"""The desktop agent on its own (no Palverse, no network): folder limits, ls/read/write/run/info, deny and auto modes.
Run: python3 desktop-agent/test_agent.py"""
import base64, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import palverse_agent as PA

tmp = Path(tempfile.mkdtemp()); box = tmp / 'Palverse'; box.mkdir(); (tmp / 'secret.txt').write_text('no')
c = {'folders': [str(box)], 'mode': 'ask'}
job = lambda kind, **args: {'id': 'dj_000000000001', 'kind': kind, 'args': args}

w = PA.do(c, job('write', path='notes/a.txt', data=base64.b64encode(b'hello').decode()))
assert Path(w['path']).read_bytes() == b'hello'
try: PA.do(c, job('write', path='notes/a.txt', data='eA==')); raise SystemExit('overwrote without asking')
except FileExistsError: pass
assert PA.do(c, job('write', path='notes/a.txt', data='eA==', overwrite=True))['size'] == 1
r = PA.do(c, job('read', path='notes/a.txt'))
assert base64.b64decode(r['data']) == b'x' and r['name'] == 'a.txt'
assert [e['name'] for e in PA.do(c, job('ls', path='notes'))['entries']] == ['a.txt']
for bad in ('../secret.txt', str(tmp / 'secret.txt'), '~/.ssh/id_rsa'):
    try: PA.do(c, job('read', path=bad)); raise SystemExit(f'read outside the folders: {bad}')
    except PermissionError: pass
out = PA.do(c, job('run', command='echo hi&&cd' if PA.WIN else 'echo hi && pwd'))
assert out['exit'] == 0 and [line.rstrip() for line in out['stdout'].splitlines()] == ['hi', str(box.resolve())]
assert PA.do(c, job('info'))['folders'] == [str(box.resolve())]
try: PA.do(c, job('format-disk')); raise SystemExit('unknown action ran')
except ValueError: pass

posted = []
PA.call = lambda conf, m, p, b=None, timeout=40: (posted.append((p, b)), (200, {}))[1]
PA.ask, PA.notify = (lambda j, m=10: False), (lambda t: None)
PA.handle(c, job('run', command='touch should-not-exist'))
assert posted[-1][1]['status'] == 'denied' and not (box / 'should-not-exist').exists()  # denied: nothing ran
PA.handle({**c, 'mode': 'auto'}, job('run', command='echo ok'))
assert posted[-1][1]['status'] == 'done' and posted[-1][1]['result']['stdout'] == 'ok\n'  # auto: no dialog
# mouse and keyboard: key combos, the 10-minute session and the top-left corner stop (no real events are posted here)
assert PA.parse_keys('cmd+shift+t') == (17, 0x100000 | 0x20000) and PA.parse_keys('enter') == (36, 0) and PA.parse_keys('Cmd + C') == (8, 0x100000)
for bad in ('cmd+nosuchkey', 'hyper+a', ''):
    try: PA.parse_keys(bad); raise SystemExit(f'accepted {bad!r}')
    except ValueError: pass
asked = []
PA.ask = lambda j, m=10: (asked.append(j['kind']), 'session')[1]
mouse = [500, 500]; PA.mouse_at = lambda: tuple(mouse)
ctl = lambda kind: {'id': 'dj_000000000002', 'kind': kind, 'args': {}, 'staff_name': 'Alex'}
assert PA.allowed(c, ctl('click')) and asked == ['click']            # asks once: "Allow 10 min"
assert PA.allowed(c, ctl('type')) and asked == ['click']             # then no dialog for 10 minutes
mouse[:] = [0, 0]
PA.ask = lambda j, m=10: (asked.append(j['kind']), False)[1]
assert not PA.allowed(c, ctl('key')) and asked == ['click', 'key']   # mouse in the top-left corner: the session ends, it asks again
PA.ask = lambda j, m=10: (asked.append(j['kind']), 'session')[1]; mouse[:] = [500, 500]
assert PA.allowed(c, ctl('run')) and asked[-1] == 'run'              # one "Allow 10 min" now covers commands too
assert PA.allowed(c, ctl('read')) and PA.allowed(c, ctl('click')) and asked[-1] == 'run'  # no more dialogs in the session
# Exercise Windows event sequences without touching the host desktop.
from unittest.mock import patch
with patch.object(PA, 'win_input') as send, patch.object(PA, 'win_check_input') as check:
    assert PA.win_desktop('key', {'keys': 'ctrl+shift+t'}) == {'pressed': 'ctrl+shift+t'}
    assert [event.kwargs['key'] for event in send.call_args_list] == [
        (17, 0, 0), (16, 0, 0), (84, 0, 0), (84, 0, 2), (16, 0, 2), (17, 0, 2)
    ]
    send.reset_mock()
    # A Mac shortcut does the same on Windows: cmd = Ctrl; punctuation keys work; Win and arrows are extended keys.
    assert PA.win_parse_keys('cmd+c') == PA.win_parse_keys('Ctrl + C') == (ord('C'), [17])
    assert PA.win_parse_keys('cmd+/') == (0xBF, [17]) and PA.win_parse_keys('ctrl++') == (0xBB, [17])
    assert PA.win_parse_keys('cmd+shift+t') == (84, [17, 16]) and PA.win_parse_keys('cmd+ctrl+a') == (65, [17])
    PA.win_desktop('key', {'keys': 'win+left'})
    assert [event.kwargs['key'] for event in send.call_args_list] == [(91, 0, 1), (37, 0, 1), (37, 0, 3), (91, 0, 3)]
    for bad in ('cmd+nosuchkey', 'hyper+a', 'fn+a', ''):
        send.reset_mock()
        try: PA.win_desktop('key', {'keys': bad}); raise SystemExit(f'accepted {bad!r}')
        except ValueError: assert not send.called  # nothing pressed
    send.reset_mock()
    assert PA.win_desktop('type', {'text': '🙂'}) == {'typed': 1}
    assert [event.kwargs['key'] for event in send.call_args_list] == [
        (0, 0xd83d, 4), (0, 0xd83d, 6), (0, 0xde42, 4), (0, 0xde42, 6)
    ]
    send.reset_mock()
    PA.win_desktop('type', {'text': 'a\r\nb\tc'})  # line breaks and tabs as the Enter and Tab keys
    assert [event.kwargs['key'] for event in send.call_args_list][::2] == [(0, 97, 4), (13, 0, 0), (0, 98, 4), (9, 0, 0), (0, 99, 4)]
    send.reset_mock(); check.reset_mock()
    with patch.object(PA, 'win_mouse', return_value=(10, 10)):
        assert PA.win_desktop('scroll', {'dy': -500}) == {'scrolled': {'dy': -50, 'dx': 0}}  # clamped, as on the Mac
    assert send.call_args_list[-1].kwargs['mouse'] == (-6000, 0x0800) and check.called
    check.side_effect = PermissionError('locked')
    send.reset_mock()
    try: PA.win_desktop('type', {'text': 'x'}); raise SystemExit('typed into a locked session')
    except PermissionError: assert not send.called
with patch.object(PA, 'WIN', True), patch.object(PA, 'win_session', return_value='disconnected'), patch.object(PA, 'APP', 'test.exe'), patch.object(PA.subprocess, 'run') as helper:
    assert PA.local_capabilities(c, 'desktop')['desktop_session'] == 'disconnected'
    assert 'desktop_session' not in PA.local_capabilities(c, 'headless')
    try: PA.win_desktop('screenshot', {}); raise AssertionError('unavailable desktop')
    except PermissionError as exc: assert 'Unattended VPS' in str(exc)
    helper.assert_not_called()
    with patch.object(PA, 'win_session', return_value='console'):
        assert PA.local_capabilities(c, 'desktop')['desktop_session'] == 'console'

# Approval for a single action does not authorize an ongoing video sender.
with patch.object(PA, 'video_available', return_value=True):
    assert PA.viewer_video({'mode':'ask'}, {'staff_name':'single capture only'}) == {}

# The Windows helper passes capture failures through the temporary folder.
def capture_failure(command, timeout):
    Path(command[-1] + '.error').write_text('Screen capture failed while reading the desktop (Win32 6).', encoding='utf8')
    return PA.subprocess.CompletedProcess(command, 2)

with patch.object(PA, 'APP', 'test.exe'), patch.object(PA, 'win_overlay'), patch.object(PA, 'win_check_desktop'), patch.object(PA.subprocess, 'run') as capture:
    capture.side_effect = capture_failure
    try: PA.win_desktop('screenshot', {}); raise AssertionError('capture should fail')
    except RuntimeError as exc: assert 'Win32 6' in str(exc)
    capture.side_effect = None
    capture.return_value = PA.subprocess.CompletedProcess([], 3762504530)
    try: PA.win_desktop('screenshot', {}); raise AssertionError('capture should fail')
    except RuntimeError as exc: assert '0xE0434352' in str(exc)

# A service must never prompt for approval, make UI notifications, or run a desktop job.
with patch.object(PA, 'ask', side_effect=AssertionError('headless prompt')), \
        patch.object(PA, 'notify', side_effect=AssertionError('headless notification')):
    PA.handle(c, job('run', command='echo headless'), service='headless')
    assert posted[-1][1]['status'] == 'denied'
    PA.handle({**c, 'mode': 'auto'}, job('open', url='https://palverse.io'), service='headless')
    assert posted[-1][1]['status'] == 'denied'
    PA.handle({**c, 'mode': 'auto'}, job('run', command='echo headless'), service='headless')
    assert posted[-1][1]['result']['stdout'].strip() == 'headless'

with patch.object(PA, 'claim_worker', return_value=True), patch.object(PA, 'worker') as worker, \
        patch.object(PA, 'serve_ui', side_effect=AssertionError('headless UI')):
    from argparse import Namespace
    PA.cmd_run(Namespace(headless=True))
    worker.assert_called_once_with(service='headless')

# Remote Chrome runs only on the paired browser worker and requires explicit auto mode.
with patch.object(PA, 'chrome_fetch', return_value={'title': 'Example Domain'}) as capture, \
        patch.object(PA, 'ask', side_effect=AssertionError('browser prompt')):
    browser_job = job('chrome_fetch', url='https://example.com/')
    PA.handle(c, browser_job, service='remote-chrome')
    PA.handle({**c, 'mode': 'auto'}, browser_job, service='headless')
    PA.handle({**c, 'mode': 'auto'}, job('run', command='echo blocked'), service='remote-chrome')
    capture.assert_not_called()
    assert posted[-1][1]['status'] == 'denied'
    PA.handle({**c, 'mode': 'auto'}, browser_job, service='remote-chrome')
    capture.assert_called_once_with(browser_job['args'])
    assert posted[-1][1]['result']['title'] == 'Example Domain'

sys.path.insert(0, str(Path(__file__).parent / 'linux'))
import remote_chrome as RC
import socket

public = (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.215.14', 443))
private = (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 443))
with patch.object(RC.socket, 'getaddrinfo', return_value=[public]):
    assert RC.public_addresses('example.com') == [public]
with patch.object(RC.socket, 'getaddrinfo', return_value=[public, private]):
    try:
        RC.public_addresses('example.com')
    except ValueError:
        pass
    else:
        raise AssertionError('a host resolving to both public and private addresses must be denied')

print('desktop agent ok')

# Stop on the overlay: every agent is refused for a while (no dialog), and Resume lifts it.
with patch.object(PA, 'ask', side_effect=AssertionError('asked after Stop')):
    PA.ui_action({'action': 'stop'})
    assert not PA.SESSIONS
    PA.handle({**c, 'mode': 'auto'}, ctl('click'))
    assert posted[-1][1]['status'] == 'denied' and 'pressed Stop' in posted[-1][1]['error']
    PA.handle(c, job('info'))
    assert posted[-1][1]['status'] == 'done'                         # info still answers
PA.ui_action({'action': 'resume'})
PA.handle({**c, 'mode': 'auto'}, job('run', command='echo again'))
assert posted[-1][1]['status'] == 'done'

# The connection check (diagnose): each failure gets its own plain-words issue, without the network.
import io, socket, urllib.error
real = (PA.socket.getaddrinfo, PA.socket.create_connection, PA._internet, PA.opener)
def net(dns=True, connect=None, internet=True, status=200, body=b'{}', raises=None):
    PA.socket.getaddrinfo = (lambda *a: [()]) if dns else (lambda *a: (_ for _ in ()).throw(socket.gaierror('no name')))
    def conn(*a, **k):
        if connect: raise connect
        raise OSError('stop after connect')  # the TLS step is not simulated: callers below stop at HTTP or before
    PA.socket.create_connection = conn; PA._internet = lambda: internet
    class Resp(io.BytesIO):
        status = 200; headers = {}
        def __enter__(s): return s
        def __exit__(s, *a): pass
    class Op:
        def open(s, req, timeout=0):
            if raises: raise raises
            if status != 200: raise urllib.error.HTTPError(req.full_url, status, 'x', {}, io.BytesIO(body))
            return Resp(body)
    PA.opener = lambda conf: Op()
ids = lambda conf: [i['id'] for i in PA.diagnose(conf)['issues']]
direct = {'server': 'https://palverse.io'}
net(dns=False); assert ids(direct) == ['dns']
net(dns=False, internet=False); assert ids(direct) == ['offline']
fw = OSError(13, 'denied'); net(connect=fw); assert ids(direct) == ['app_blocked']
net(connect=TimeoutError('timed out')); assert ids(direct) == ['blocked']
viaproxy = {'server': 'https://palverse.io', 'proxy': 'http://proxy.local:8080', 'token': 't'}
net(status=407); assert ids(viaproxy) == ['proxy_auth']
net(status=401); assert ids(viaproxy) == ['removed']
net(status=403, body=b'<html>Blocked by policy</html>'); assert ids(viaproxy) == ['filtered']
net(raises=urllib.error.URLError(ConnectionRefusedError('refused'))); assert ids(viaproxy) == ['proxy']
net(status=200); assert ids(viaproxy) == []
# An expired certificate: Palverse's own (Let's Encrypt) = this computer's clock; another issuer = HTTPS inspection, which may be trusted
expired = PA.ssl.SSLCertVerificationError(1, 'certificate verify failed'); expired.verify_message = 'certificate has expired'
shown = lambda issuer: (lambda conf, host: {'host': host, 'sha256': 'a' * 64, 'issuer': issuer, 'subject': '', 'expires': ''})
real_cert = PA.presented_cert
PA.presented_cert = shown("Let's Encrypt, YE2"); net(raises=urllib.error.URLError(expired)); assert ids(viaproxy) == ['clock']
PA.presented_cert = shown('Acme Corp, Acme Inspection CA'); d = PA.diagnose(viaproxy)
assert [(i['id'], i['action'], i['cert']['sha256']) for i in d['issues']] == [('tls_inspected', 'trust_cert', 'a' * 64)]
PA.presented_cert = shown(''); assert ids(viaproxy) == ['tls_inspected']  # issuer unreadable: still offer to trust it by fingerprint
PA.presented_cert = real_cert
d = PA.diagnose({**viaproxy, 'proxy': ''} | {'proxy': 'http://proxy.local:8080'}); assert d['proxy'] == 'http://proxy.local:8080'
PA.socket.getaddrinfo, PA.socket.create_connection, PA._internet, PA.opener = real
try: PA.ui_action({'action': 'proxy', 'proxy': 'proxy.local'}); raise SystemExit('accepted a proxy without scheme and port')
except ValueError: pass
print('diagnose ok')

if not PA.WIN:
    def turn(command, terminal='tab1', **kw):
        return PA.shell_turn(c, {**job('run', command=command, timeout=2), 'terminal': terminal, **kw})
    try:
        r = turn('cd notes && export PV_TEST=kept; echo $$')
        pid = r['stdout'].strip()
        assert r['next_cwd'] == str(box.resolve() / 'notes')
        r = turn('printf "%s %s" "$PV_TEST" "$$"', terminal_resume=True)
        assert r['stdout'] == 'kept ' + pid, r
        assert turn('false')['exit'] == 1
        assert turn('echo "$PV_TEST"; pwd', 'tab2')['stdout'] == '\n' + str(box.resolve()) + '\n'
        assert turn('exit')['closed']
        assert turn('echo unexpected', terminal_resume=True)['closed']
        assert turn('', 'tab2', terminal_close=True)['closed']
        assert not PA._shells
        from unittest.mock import patch
        with patch.object(PA, 'SHELL_IDLE', 0.05):
            turn('cd notes')
            timer = next(iter(PA._shells.values()))[1]
            timer.join(2)
            assert not PA._shells
            assert turn('echo unexpected', terminal_resume=True)['closed']
    finally:
        PA.end_shells()
    print('terminal sessions ok')
