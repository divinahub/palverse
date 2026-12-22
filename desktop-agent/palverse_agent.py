#!/usr/bin/env python3
"""Palverse desktop agent: lets your Palverse AI agents use this computer, with your permission.

Standard library only (Python 3.9+). Native apps for macOS and Windows, with a terminal mode on Linux.
It asks Palverse for work over HTTPS (PROTOCOL.md) and serves settings on loopback only.

  python3 palverse_agent.py pair CODE [--name "Sam's MacBook"] [--server https://palverse.io]
  python3 palverse_agent.py                     run, with its settings page at http://127.0.0.1:47860 (Ctrl+C stops it)
  python3 palverse_agent.py ui                  open the settings page (pair, mode, folders, permissions, run as a service, log)
  python3 palverse_agent.py run --headless      CLI-only worker for services (enable mode auto to accept jobs; --log FILE writes its output there)
  python3 palverse_agent.py status
  python3 palverse_agent.py mode ask|auto       ask = a dialog before every action (default); auto = run allowed actions without asking
  python3 palverse_agent.py folders [add PATH | remove PATH]    folders agents may read and write (default ~/Palverse)
  python3 palverse_agent.py session MINUTES     how long "Allow …" in the dialog lasts (default 10)
  python3 palverse_agent.py proxy [URL | off]   show, set or clear the proxy (http://host:port)
  python3 palverse_agent.py unpair              forget the pairing on this computer (also remove it in Palverse)

Mouse and keyboard (macOS and Windows): on macOS allow Accessibility for the app running this in System Settings → Privacy & Security;
Windows needs no permission, only an unlocked session (and the agent as administrator to control apps that run as administrator).
Shortcuts use the Mac's names on both: cmd+c is Ctrl+C on Windows.
"Allow N min" in the dialog lets that agent act (commands, files, mouse, keyboard) without asking for N minutes; move the mouse to the
TOP-LEFT corner of the screen to stop it at once (the next action asks again).
"""
import threading
import argparse, base64, ctypes, ctypes.util, getpass, hashlib, http.client, json, os, platform, re, signal, socket, ssl, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

VERSION = '0.9.11'
PROTOCOL = 1
DEFAULT_SERVER = 'https://palverse.io'
MAC = sys.platform == 'darwin'
WIN = os.name == 'nt'
READ_MAX = 10 * 1024 * 1024
OUT_MAX = 100_000          # characters of a command's output sent back
RUN_TIMEOUT_MAX = 300
ASK_TIMEOUT_S = 120        # an unanswered dialog counts as Deny
CONTROL = {'click', 'move', 'drag', 'scroll', 'type', 'key', 'open', 'screenshot', 'screen'}  # mouse, keyboard, screen
HEADLESS_KINDS = {'info', 'run', 'ls', 'read', 'write'}
SESSION_MIN = 10           # "Allow 10 min" (python3 palverse_agent.py session MINUTES): covers every action of that agent
STOP_HOLD_S = 120           # after Stop on the overlay, the computer refuses agents' jobs this long
CORNER = 4                 # the mouse within this many points of the top-left corner = stop the session
SESSIONS = {}              # agent name -> session end (time.time())


def conf_dir():
    own = Path(__file__).resolve().with_name('config')  # made by windows/palverse-agent.ps1: its own pairing, can use a different server from the app
    if own.is_dir(): return own
    if MAC: return Path.home() / 'Library' / 'Application Support' / 'Palverse Agent'
    if os.name == 'nt': return Path(os.environ.get('APPDATA', Path.home())) / 'Palverse Agent'
    return Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'palverse-agent'


CONF = conf_dir() / 'config.json'


def load():
    try: return json.loads(CONF.read_text())
    except (OSError, ValueError): return {}


def save(c):
    CONF.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONF.with_suffix('.tmp'); tmp.write_text(json.dumps(c, indent=1))
    if os.name != 'nt': os.chmod(tmp, 0o600)
    # On Windows the replace fails while another process (antivirus, the indexer) briefly has
    # config.json open, so retry for about a second.
    for i in range(20):
        try: tmp.replace(CONF); return
        except PermissionError:
            if os.name != 'nt' or i == 19: raise
            time.sleep(0.05)


def say(msg): print(time.strftime('%H:%M:%S'), msg, flush=True)


# ---------------------------------------------------------------- talking to Palverse
def call(c, method, path, body=None, timeout=40, base=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request((base or c['server']).rstrip('/') + path, data=data, method=method, headers={
        'Content-Type': 'application/json', 'User-Agent': f'palverse-desktop-agent/{VERSION}', 'X-Palverse-Protocol': str(PROTOCOL),
        **({'Authorization': 'Bearer ' + c['token']} if c.get('token') else {})})
    try:
        with opener(c).open(req, timeout=timeout) as r:
            raw = r.read(); return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b'{}')
        except ValueError: return e.code, {}


# ---------------------------------------------------------------- the connection: proxy, and why it fails (shown in the apps)
def proxy_url(c):
    """The proxy set in this agent's settings, else the one the Windows app found for palverse.io (it reads PAC/WPAD,
    which Python cannot), else '' (Python's own: HTTPS_PROXY, the Windows/macOS proxy setting)."""
    return str(c.get('proxy') or os.environ.get('PALVERSE_SYSTEM_PROXY') or '').strip()


_OPENERS = {}


def opener(c):
    p = proxy_url(c)
    if p not in _OPENERS:
        _OPENERS[p] = urllib.request.build_opener(*([urllib.request.ProxyHandler({'http': p, 'https': p})] if p else []), _PinnedHandler())
    return _OPENERS[p]


# ---------------------------------------------------------------- a certificate the person trusted (company HTTPS inspection)
# Some company networks replace Palverse's certificate with their own (HTTPS inspection), sometimes with one Windows does
# not trust or that has expired. The person may then trust that exact certificate, after seeing who issued it and its
# SHA-256 fingerprint (IT can confirm it). config 'trusted_certs': {host: {host, sha256, issuer, subject, expires}}.
# It is used only when the normal check fails, only for that host, and only for that exact certificate: any other one
# is still refused. PINNED_IN_USE: hosts reached through a trusted certificate since the agent started.
PINNED_IN_USE = set()


def _unverified():
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    return ctx


def cert_info(host, der):
    """{host, sha256, issuer, subject, expires} of a DER certificate (names: organization and common name)."""
    info = {'host': host, 'sha256': hashlib.sha256(der).hexdigest(), 'issuer': '', 'subject': '', 'expires': ''}
    path = None
    try:
        with tempfile.NamedTemporaryFile('w', suffix='.pem', delete=False) as f: path = f.name; f.write(ssl.DER_cert_to_PEM_cert(der))
        d = ssl._ssl._test_decode_cert(path)  # the only parser in the standard library (CPython's own tests use it)
        name = lambda k: ', '.join(v for rdn in d.get(k, ()) for a, v in rdn if a in ('organizationName', 'commonName'))
        info.update(issuer=name('issuer'), subject=name('subject'), expires=d.get('notAfter', ''))
    except Exception: pass  # the fingerprint alone still identifies it
    finally:
        if path:
            try: os.unlink(path)
            except OSError: pass
    return info


def _tls_to(c, host, context):
    """An HTTPS connection to host:443 with this context, through the proxy, if any (not yet connected)."""
    from urllib.parse import urlsplit, unquote
    p = proxy_url(c) or urllib.request.getproxies().get('https', '')
    if not p: return http.client.HTTPSConnection(host, 443, timeout=10, context=context)
    u = urlsplit(p if '://' in p else 'http://' + p)
    h = http.client.HTTPSConnection(u.hostname, u.port or 8080, timeout=10, context=context)
    auth = {'Proxy-Authorization': 'Basic ' + base64.b64encode(f'{unquote(u.username)}:{unquote(u.password or "")}'.encode()).decode()} if u.username else {}
    h.set_tunnel(host, 443, auth)
    return h


def presented_cert(c, host):
    """The certificate this computer is shown for host, without checking it (through the proxy, if any) -> cert_info."""
    h = _tls_to(c, host, _unverified())
    try: h.connect(); return cert_info(host, h.sock.getpeercert(True))
    finally: h.close()


def cert_preview(c):
    """For "trust my company's certificate" while pairing: the certificate this network shows for Palverse, unless there is
    nothing to trust. -> {'note', 'cert'?}; 'cert' only for a certificate that fails the normal check and is not Palverse's own."""
    from urllib.parse import urlsplit
    host = urlsplit(c.get('server') or DEFAULT_SERVER).hostname or 'palverse.io'
    h = _tls_to(c, host, ssl.create_default_context())
    try: h.connect(); return {'note': f'This computer trusts the certificate {host} shows: nothing to trust. Pairing…'}
    except ssl.SSLCertVerificationError: pass
    except (OSError, ssl.SSLError, http.client.HTTPException) as e:
        raise ValueError(f'Could not reach {host} ({e}): see Connection.') from e
    finally: h.close()
    try: cert = presented_cert(c, host)
    except (OSError, ssl.SSLError, http.client.HTTPException) as e: raise ValueError(f'Could not read the certificate for {host} ({e}).') from e
    if "Let's Encrypt" in cert['issuer']:
        raise ValueError("This network shows Palverse's own certificate, and this computer refuses it: set the date and time automatically, then pair.")
    return {'note': 'Check the certificate before trusting it.', 'cert': cert}


class _PinnedHTTPS(http.client.HTTPSConnection):
    """HTTPS as usual; when the certificate fails the normal check, accept it only if it is exactly the one the person trusted for this host."""
    def connect(self):
        try: return super().connect()
        except ssl.SSLCertVerificationError:
            host = self._tunnel_host or self.host
            pin = (load().get('trusted_certs') or {}).get(host)
            if self.sock: self.sock.close(); self.sock = None
            if not pin: raise
        context, self._context = self._context, _unverified()
        try: super().connect()
        finally: self._context = context
        if hashlib.sha256(self.sock.getpeercert(True)).hexdigest() != pin['sha256']:
            self.sock.close(); self.sock = None
            e = ssl.SSLCertVerificationError(1, f'the certificate for {host} is not the one trusted on this computer')
            e.verify_message = 'the certificate is not the one trusted on this computer'
            raise e
        PINNED_IN_USE.add(host)


class _PinnedHandler(urllib.request.HTTPSHandler):
    def https_open(self, req): return self.do_open(_PinnedHTTPS, req, context=self._context)


IT_MESSAGE = ('Please allow this computer to reach Palverse: outgoing HTTPS (TCP 443) to palverse.io and agent.palverse.io, '
              'without HTTPS inspection for these two hosts. Palverse Agent opens no incoming port.')


def _internet():  # can this computer reach the internet at all (two public resolvers, port 443)?
    for ip in ('1.1.1.1', '8.8.8.8'):
        try: socket.create_connection((ip, 443), 4).close(); return True
        except OSError: pass
    return False


def _blocked_here(e):  # refused by this computer itself (firewall rule or security software), not by the network
    return getattr(e, 'winerror', None) == 10013 or getattr(e, 'errno', None) in (1, 13)


def diagnose(c=None):
    """Why this computer cannot reach Palverse, in plain words, and what fixes it. -> {'checked', 'proxy', 'issues': [...]}.
    Each issue: id, level (error | warn), title, detail, fix, action (one the app runs: fix_windows, proxy, pair) and
    it (only the network's administrators can fix it: the app offers IT_MESSAGE to copy). No issues = Palverse is reachable."""
    import ssl
    from urllib.parse import urlsplit
    c = c or load()
    server = (c.get('server') or DEFAULT_SERVER).rstrip('/'); host = urlsplit(server).hostname or 'palverse.io'
    proxy = proxy_url(c) or urllib.request.getproxies().get('https', '')
    issues = []
    def add(id, title, detail, fix, action=None, it=False, level='error', cert=None):
        issues.append({'id': id, 'level': level, 'title': title, 'detail': detail, 'fix': fix, 'action': action, 'it': it,
                       **({'cert': cert} if cert else {})})
    def done(): return {'checked': time.time(), 'proxy': proxy, 'issues': issues, 'it_message': IT_MESSAGE}
    def no_internet():
        add('offline', 'This computer is not connected to the internet',
            'It cannot reach any website, not only Palverse.', 'Check Wi-Fi or the network cable, then press Check again.')
    def tls_problem(e):
        """The certificate failed the normal check. True when it is the one the person trusted (carry on), else adds the issue.
        Palverse's own (Let's Encrypt) certificate shown as expired = this computer's clock; any other issuer = HTTPS inspection."""
        msg = str(getattr(e, 'verify_message', '') or getattr(e, 'reason', '') or e)
        try: cert = presented_cert(c, host)
        except (OSError, ssl.SSLError, http.client.HTTPException): cert = None
        pin = (c.get('trusted_certs') or {}).get(host)
        if cert and pin and cert['sha256'] == pin['sha256']: PINNED_IN_USE.add(host); return True
        own = cert and "Let's Encrypt" in cert['issuer']
        if ('expired' in msg or 'not yet valid' in msg) and (own or not cert):
            add('clock', "This computer's date or time is wrong", f'The secure connection was refused: {msg}.',
                'Set the date, time and time zone automatically in the system settings, then press Check again.')
        else:
            by = f" with one issued by {cert['issuer']}" if cert and cert['issuer'] else ''
            add('tls_inspected', 'The network inspects secure (HTTPS) traffic',
                f'A company proxy or security product replaces Palverse\'s certificate{by} ({msg}), so the agent cannot trust the connection.',
                "Ask IT to exempt palverse.io and agent.palverse.io from HTTPS inspection, or to install the company's root certificate "
                "in this computer's trusted certificates. On your company's network, you may instead trust this certificate"
                + (' (press Trust this certificate).' if cert else '.'), it=True, action='trust_cert' if cert else None, cert=cert)
        return False
    if not proxy:  # direct: name, then a connection, then the secure handshake
        try: socket.getaddrinfo(host, 443)
        except OSError:
            if _internet(): add('dns', f'The network does not find {host}',
                                'Its DNS filter blocks the address, or the DNS server is not working.',
                                f'Ask IT to allow {host} and agent.{host}. Changing DNS to 1.1.1.1 or 8.8.8.8 may also help.', it=True)
            else: no_internet()
            return done()
        try: socket.create_connection((host, 443), 6).close()
        except OSError as e:
            if _blocked_here(e):
                add('app_blocked', 'This computer blocks Palverse Agent from the internet',
                    'A firewall rule or security software on this computer stops the agent (other apps may still work).',
                    'Press Fix it: Windows asks for an administrator once, then allows Palverse Agent in Windows Firewall and Defender.'
                    if os.name == 'nt' else 'Allow Palverse Agent (outgoing HTTPS) in the firewall or security software on this computer.',
                    action='fix_windows' if os.name == 'nt' else None)
            elif _internet():
                add('blocked', f'The network blocks {host}',
                    f'Other websites work, but the connection to {host} on port 443 fails ({e}).',
                    'If your network needs a proxy, enter it below. Otherwise ask IT to allow Palverse.', action='proxy', it=True)
            else: no_internet()
            return done()
        try:
            with socket.create_connection((host, 443), 8) as raw, ssl.create_default_context().wrap_socket(raw, server_hostname=host): pass
        except ssl.SSLCertVerificationError as e:
            if not tls_problem(e): return done()
        except (ssl.SSLError, OSError) as e:
            add('tls_cut', 'The network cuts the secure connection to Palverse', f'The HTTPS handshake was interrupted ({e}).',
                'A firewall or web filter is in the way: ask IT to allow palverse.io and agent.palverse.io.', it=True)
            return done()
    req = urllib.request.Request(server + '/api/device/hello', headers={'User-Agent': f'palverse-desktop-agent/{VERSION}',
                                 **({'Authorization': 'Bearer ' + c['token']} if c.get('token') else {})})
    try:
        with opener(c).open(req, timeout=10) as r: status, headers, body = r.status, r.headers, r.read(4000)
    except urllib.error.HTTPError as e: status, headers, body = e.code, e.headers, e.read(4000)
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, 'reason', e)
        if isinstance(reason, ssl.SSLCertVerificationError): tls_problem(reason)
        elif proxy: add('proxy', 'The proxy does not answer', f'{proxy} could not be reached ({reason}).',
                        'Check the proxy address below (ask IT for it), or clear it if this network needs none.', action='proxy')
        else: add('http', 'Palverse could not be reached', str(reason), 'Press Check again in a minute; if it stays, ask IT.', it=True)
        return done()
    try: palverse = isinstance(json.loads(body or b'{}'), dict)
    except ValueError: palverse = False
    if status == 407:
        add('proxy_auth', 'The proxy needs a sign-in', 'The network\'s proxy asks for a user name and password.',
            'Enter the proxy below as http://user:password@proxy:port (ask IT for it).', action='proxy')
    elif not palverse and status in (200, 302, 403, 451, 511):
        add('filtered', 'A web filter blocks Palverse', f'Something on the network answered instead of Palverse (HTTP {status}).',
            'Ask IT to allow palverse.io and agent.palverse.io in the web filter.', it=True)
    elif status == 401 and c.get('token'):
        add('removed', 'This computer was removed in Palverse', 'Its pairing no longer works.',
            'In Palverse, open Computers → Add a computer, then pair again with the new code.', action='pair')
    elif status >= 500:
        add('server', 'Palverse is not answering right now', f'Palverse answered HTTP {status}; this is on Palverse\'s side.',
            'Wait a few minutes; the agent reconnects by itself.', level='warn')
    try:
        from email.utils import parsedate_to_datetime
        skew = abs(parsedate_to_datetime(headers['Date']).timestamp() - time.time())
        if skew > 300: add('clock', "This computer's clock is off", f'It differs from Palverse by {int(skew // 60)} minutes.',
                           'Set the date and time automatically in the system settings.', level='warn')
    except (TypeError, ValueError, KeyError): pass
    pinned = sorted(h for h in PINNED_IN_USE if h in (c.get('trusted_certs') or {}))
    if pinned:
        cert = c['trusted_certs'][pinned[0]]
        add('trusted_cert', 'Palverse is reached through a certificate you trusted',
            f"The network replaces Palverse's certificate for {', '.join(pinned)}; this computer accepts the one issued by "
            f"{cert.get('issuer') or 'an unknown issuer'} (SHA-256 {cert['sha256'][:16]}…). The network can see what the agent sends.",
            'Nothing to do while this is your company\'s network. Press Stop trusting it to refuse that certificate again.',
            action='untrust_cert', level='warn', cert=cert)
    up = STATE.get('upload')
    if not [i for i in issues if i['level'] == 'error'] and up:
        try: opener(c).open(urllib.request.Request(up + '/api/device/hello', headers={'User-Agent': f'palverse-desktop-agent/{VERSION}'}), timeout=8).close()
        except urllib.error.HTTPError: pass
        except (urllib.error.URLError, OSError) as e:
            add('upload', f'{urlsplit(up).hostname} is blocked', f'Screenshots and files go through {host} instead, which is slower ({getattr(e, "reason", e)}).',
                f'Ask IT to allow {urlsplit(up).hostname} as well.', it=True, level='warn')
    return done()


def diagnosis_text(d):
    if not d['issues']: return 'No problem found: Palverse is reachable from this computer.'
    return '\n'.join(f"[{i['level']}] {i['title']}: {i['detail']} Fix: {i['fix']}" for i in d['issues'])


# ---------------------------------------------------------------- asking the person
def osa(script):
    return subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=ASK_TIMEOUT_S + 10)


def q(s): return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def ask_terminal(prompt, timeout=ASK_TIMEOUT_S):
    """A line typed in the terminal, or '' (= Deny) when none comes in time: a late answer must not run an old job."""
    try:
        if not sys.stdin.isatty(): return input(prompt)
    except (AttributeError, EOFError): return ''  # no terminal at all (pythonw)
    print(prompt, end='', flush=True)
    end = time.time() + timeout
    if WIN:
        import msvcrt
        while msvcrt.kbhit(): msvcrt.getwch()  # keys pressed before the question are not an answer to it
        line = ''
        while time.time() < end:
            if not msvcrt.kbhit(): time.sleep(0.05); continue
            ch = msvcrt.getwch()
            if ch in '\r\n': print(); return line
            if ch == '\x03': raise KeyboardInterrupt
            if ch in '\x00\xe0': msvcrt.getwch(); continue  # an arrow or function key comes as two characters
            if ch == '\b':
                if line: line = line[:-1]; print('\b \b', end='', flush=True)
            else: line += ch; print(ch, end='', flush=True)
    else:
        import select, termios
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
        if select.select([sys.stdin], [], [], timeout)[0]: return sys.stdin.readline()
    print('\nNo answer: denied.')
    return ''


def ask(job, minutes=SESSION_MIN):
    """'once' / 'session' (this agent may act for `minutes` without asking) when the person allows it, else False.
    Native app dialog or terminal prompt."""
    who = job.get('staff_name') or 'An agent'
    text = (f"{who} wants to use this computer\n\n{job.get('summary') or job['kind']}\n\nAsked by {job.get('by') or 'someone'} in Palverse."
            f"\n\n“Allow {minutes} min” lets {who} use this computer (commands, files, mouse, keyboard) without asking again for {minutes} minutes. "
            "Move the mouse to the top-left corner of the screen to stop it.")
    if MAC:
        try:
            r = osa(f'display dialog {q(text[:1200])} with title "Palverse" buttons {{"Deny", "Allow once", "Allow {minutes} min"}} default button "Deny" '
                    f'cancel button "Deny" with icon caution giving up after {ASK_TIMEOUT_S}')
            if r.returncode or 'gave up:true' in r.stdout: return False
            return 'session' if f'button returned:Allow {minutes} min' in r.stdout else 'once' if 'button returned:Allow once' in r.stdout else False
        except (OSError, subprocess.TimeoutExpired): return False
    if WIN and APP:
        try:
            r = subprocess.run([APP, '--ask', text.replace('\0', '')[:6000], str(minutes), str(ASK_TIMEOUT_S)], timeout=ASK_TIMEOUT_S + 5)
            return {10: 'once', 11: 'session'}.get(r.returncode, False)
        except (OSError, subprocess.TimeoutExpired):
            return False
    a = ask_terminal(f'\n{text}\nAllow? [y = once / s = {minutes} min / N] ').strip().lower()
    return 'session' if a == 's' else 'once' if a in ('y', 'yes') else False


def notify(text):
    """A notification of what an agent does (Settings → Show notifications of what agents do; on unless turned off)."""
    if load().get('notify') is False: return
    if MAC:
        try: osa(f'display notification {q(text[:200])} with title "Palverse"')
        except (OSError, subprocess.TimeoutExpired): pass


# ---------------------------------------------------------------- mouse and keyboard (macOS: CoreGraphics through ctypes)
class _Pt(ctypes.Structure): _fields_ = [('x', ctypes.c_double), ('y', ctypes.c_double)]
class _Sz(ctypes.Structure): _fields_ = [('width', ctypes.c_double), ('height', ctypes.c_double)]
class _Rect(ctypes.Structure): _fields_ = [('origin', _Pt), ('size', _Sz)]

KEYS = {'return': 36, 'enter': 36, 'tab': 48, 'space': 49, 'delete': 51, 'backspace': 51, 'escape': 53, 'esc': 53, 'forwarddelete': 117,
        'left': 123, 'right': 124, 'down': 125, 'up': 126, 'home': 115, 'end': 119, 'pageup': 116, 'pagedown': 121,
        **{f'f{i + 1}': c for i, c in enumerate((122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111))},
        **dict(zip('asdfhgzxcv', (0, 1, 2, 3, 4, 5, 6, 7, 8, 9))), 'b': 11, 'q': 12, 'w': 13, 'e': 14, 'r': 15, 'y': 16, 't': 17,
        '1': 18, '2': 19, '3': 20, '4': 21, '6': 22, '5': 23, '=': 24, '9': 25, '7': 26, '-': 27, '8': 28, '0': 29, ']': 30, 'o': 31,
        'u': 32, '[': 33, 'i': 34, 'p': 35, 'l': 37, 'j': 38, "'": 39, 'k': 40, ';': 41, '\\': 42, ',': 43, '/': 44, 'n': 45, 'm': 46,
        '.': 47, '`': 50}
MODS = {'cmd': 0x100000, 'command': 0x100000, 'shift': 0x20000, 'alt': 0x80000, 'option': 0x80000, 'opt': 0x80000,
        'ctrl': 0x40000, 'control': 0x40000, 'fn': 0x800000}


def parse_keys(combo):
    """'cmd+shift+t' -> (keycode, flags). ValueError for an unknown key."""
    parts = [x.strip().lower() for x in str(combo).replace(' ', '').split('+') if x.strip()]
    if not parts: raise ValueError('no key')
    *mods, key = parts
    if key not in KEYS: raise ValueError(f'unknown key {key!r} (keys: letters, digits, enter, tab, esc, space, delete, arrows, home, end, pageup, pagedown, f1-f12)')
    flags = 0
    for m in mods:
        if m not in MODS: raise ValueError(f'unknown modifier {m!r} (cmd, shift, alt/option, ctrl, fn)')
        flags |= MODS[m]
    return KEYS[key], flags


_CG = None
def cg():
    """CoreGraphics + CoreFoundation, loaded on first use (macOS only)."""
    global _CG
    if _CG: return _CG
    if not MAC: raise NotImplementedError('mouse and keyboard work on macOS and Windows')
    g = ctypes.cdll.LoadLibrary(ctypes.util.find_library('ApplicationServices'))
    f = ctypes.cdll.LoadLibrary(ctypes.util.find_library('CoreFoundation'))
    V, U32, I32 = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int32
    g.CGEventCreateMouseEvent.restype, g.CGEventCreateMouseEvent.argtypes = V, [V, U32, _Pt, U32]
    g.CGEventCreateKeyboardEvent.restype, g.CGEventCreateKeyboardEvent.argtypes = V, [V, ctypes.c_uint16, ctypes.c_bool]
    g.CGEventCreateScrollWheelEvent2.restype, g.CGEventCreateScrollWheelEvent2.argtypes = V, [V, U32, U32, I32, I32, I32]
    g.CGEventCreate.restype, g.CGEventCreate.argtypes = V, [V]
    g.CGEventGetLocation.restype, g.CGEventGetLocation.argtypes = _Pt, [V]
    g.CGEventPost.argtypes = [U32, V]
    g.CGEventSetFlags.argtypes = [V, ctypes.c_uint64]
    g.CGEventSetIntegerValueField.argtypes = [V, U32, ctypes.c_int64]
    g.CGEventKeyboardSetUnicodeString.argtypes = [V, ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint16)]
    g.CGMainDisplayID.restype = U32
    g.CGDisplayBounds.restype, g.CGDisplayBounds.argtypes = _Rect, [U32]
    g.CGDisplayPixelsWide.restype, g.CGDisplayPixelsWide.argtypes = ctypes.c_size_t, [U32]
    g.CGPreflightPostEventAccess.restype = ctypes.c_bool
    g.CGRequestPostEventAccess.restype = ctypes.c_bool
    f.CFRelease.argtypes = [V]
    _CG = (g, f)
    return _CG


def screen_info():
    g, _ = cg(); d = g.CGMainDisplayID(); b = g.CGDisplayBounds(d)
    return {'width': int(b.size.width), 'height': int(b.size.height), 'scale': round(g.CGDisplayPixelsWide(d) / max(1, b.size.width), 2)}


def mouse_at():
    if WIN: return win_mouse()
    g, f = cg(); e = g.CGEventCreate(None); p = g.CGEventGetLocation(e); f.CFRelease(e); return p.x, p.y


def can_control():
    g, _ = cg()
    if not g.CGPreflightPostEventAccess():
        raise PermissionError(f'macOS does not allow {listed_as()} to use the mouse and keyboard yet: the person must switch on '
                              f'“{listed_as()}” in System Settings → Privacy & Security → Accessibility (if it is on, remove it with − '
                              f'and add it again), then quit and reopen {listed_as()}; then ask again')


PV_EVENT_MARK = 0x50564147  # kCGEventSourceUserData on the agent's own events: the Mac app's Stop button ignores them


def _post(e, flags=None):
    g, f = cg()
    if flags is not None: g.CGEventSetFlags(e, flags)
    g.CGEventSetIntegerValueField(e, 42, PV_EVENT_MARK)
    g.CGEventPost(0, e); f.CFRelease(e)


def point(a, key_x='x', key_y='y'):
    s = screen_info()
    try: x, y = float(a[key_x]), float(a[key_y])
    except (KeyError, TypeError, ValueError): raise ValueError(f'give {key_x} and {key_y} (points, as in the screenshot)') from None
    if not (0 <= x <= s['width'] and 0 <= y <= s['height']): raise ValueError(f'({x:.0f}, {y:.0f}) is off the screen ({s["width"]}x{s["height"]})')
    return _Pt(x, y)


def click(a):
    g, _ = cg(); p = point(a)
    right = a.get('button') == 'right'
    down, up = (3, 4) if right else (1, 2)
    n = 2 if a.get('double') else 1
    overlay('point', [round(p.x), round(p.y)])
    _post(g.CGEventCreateMouseEvent(None, 5, p, 0)); time.sleep(0.05)  # move there first
    for i in range(1, n + 1):
        for t in (down, up):
            e = g.CGEventCreateMouseEvent(None, t, p, 1 if right else 0)
            g.CGEventSetIntegerValueField(e, 1, i)  # kCGMouseEventClickState: 2 = the second click of a double click
            _post(e); time.sleep(0.03)
    return {'clicked': [p.x, p.y], 'button': 'right' if right else 'left', 'double': n == 2}


def drag(a):
    g, _ = cg(); p1, p2 = point(a, 'x', 'y'), point(a, 'x2', 'y2')
    overlay('point', [round(p1.x), round(p1.y)])
    _post(g.CGEventCreateMouseEvent(None, 5, p1, 0)); _post(g.CGEventCreateMouseEvent(None, 1, p1, 0))
    for i in range(1, 11):
        q = _Pt(p1.x + (p2.x - p1.x) * i / 10, p1.y + (p2.y - p1.y) * i / 10)
        _post(g.CGEventCreateMouseEvent(None, 6, q, 0)); overlay('cursor', [round(q.x), round(q.y)]); time.sleep(0.02)
    _post(g.CGEventCreateMouseEvent(None, 2, p2, 0))
    return {'dragged': [[p1.x, p1.y], [p2.x, p2.y]]}


def type_text(text):
    g, _ = cg(); units = list(str(text)[:2000].encode('utf-16-le'))
    u16 = [units[i] | (units[i + 1] << 8) for i in range(0, len(units), 2)]
    for i in range(0, len(u16), 16):  # a few characters per event
        chunk = (ctypes.c_uint16 * len(u16[i:i + 16]))(*u16[i:i + 16])
        for down in (True, False):
            e = g.CGEventCreateKeyboardEvent(None, 0, down)
            g.CGEventKeyboardSetUnicodeString(e, len(chunk), chunk); _post(e, 0)
        time.sleep(0.01)
    return {'typed': len(str(text)[:2000])}


def press(combo):
    g, _ = cg(); code, flags = parse_keys(combo)
    for down in (True, False): _post(g.CGEventCreateKeyboardEvent(None, code, down), flags)
    return {'pressed': combo}


def scroll(a):
    g, _ = cg()
    dy, dx = int(a.get('dy') or 0), int(a.get('dx') or 0)  # lines; positive dy = up, negative = down
    if a.get('x') is not None:
        p = point(a); overlay('point', [round(p.x), round(p.y)]); _post(g.CGEventCreateMouseEvent(None, 5, p, 0))
    else: overlay('foreground')
    _post(g.CGEventCreateScrollWheelEvent2(None, 1, 2, max(-50, min(50, dy)), max(-50, min(50, dx)), 0))
    return {'scrolled': {'dy': dy, 'dx': dx}}


# ---------------------------------------------------------------- actions
# ---------------------------------------------------------------- Windows desktop (physical pixels on the primary display)
def win_user32():
    return ctypes.WinDLL('user32', use_last_error=True)


def win_init():
    # DPI awareness must be set before asking Windows for screen coordinates.
    user = win_user32()
    try:
        user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        user.SetProcessDPIAware()


def win_mouse():
    from ctypes.wintypes import POINT
    p = POINT()
    if not win_user32().GetCursorPos(ctypes.byref(p)):
        raise ctypes.WinError(ctypes.get_last_error())
    return p.x, p.y


def win_input(*, mouse=None, key=None, mice=None):
    """Submit one mouse or keyboard event, or `mice`: several mouse events (dx, dy, data, flags) in one SendInput call,
    which Windows applies together (nothing else's input lands between them). Pointer-sized fields for both Windows ABIs."""
    from ctypes.wintypes import DWORD, LONG, WORD
    ptr = ctypes.c_size_t

    class Mouse(ctypes.Structure):
        _fields_ = [('dx', LONG), ('dy', LONG), ('data', DWORD), ('flags', DWORD), ('time', DWORD), ('extra', ptr)]

    class Key(ctypes.Structure):
        _fields_ = [('vk', WORD), ('scan', WORD), ('flags', DWORD), ('time', DWORD), ('extra', ptr)]

    class Event(ctypes.Union):
        _fields_ = [('mouse', Mouse), ('key', Key)]

    class Input(ctypes.Structure):
        _fields_ = [('kind', DWORD), ('event', Event)]

    if mice:
        events = (Input * len(mice))(*[Input(0, Event(mouse=Mouse(*m))) for m in mice])
        if win_user32().SendInput(len(mice), events, ctypes.sizeof(Input)) != len(mice):
            raise PermissionError('Windows rejected input. The target must be in the unlocked desktop and run at the same privilege level.')
        return
    event = Input(0, Event(mouse=Mouse(0, 0, *mouse))) if mouse else Input(1, Event(key=Key(*key)))
    if not win_user32().SendInput(1, ctypes.byref(event), ctypes.sizeof(event)):
        raise PermissionError('Windows rejected input. The target must be in the unlocked desktop and run at the same privilege level.')


def win_point(a, x='x', y='y'):
    user = win_user32()
    p = [round(float(a[x])), round(float(a[y]))]
    if not (0 <= p[0] < user.GetSystemMetrics(0) and 0 <= p[1] < user.GetSystemMetrics(1)):
        raise ValueError('coordinates must be inside the primary display')
    return p


def overlay(scope, point=None):
    """Tell the native app (Windows or Mac) where the agent works, for its "Palverse is working here" overlay."""
    channel = os.environ.get('PALVERSE_OVERLAY_CHANNEL')
    if not channel:
        return
    try:
        print(channel + json.dumps({'scope': scope, 'point': point}), flush=True)
    except OSError:
        pass  # Feedback is optional if the native app has closed.


win_overlay = overlay


def win_move(a, scope='point'):
    p = win_point(a)
    if not win_user32().SetCursorPos(*p):
        raise ctypes.WinError(ctypes.get_last_error())
    win_overlay(scope, p)
    return p


WIN_KEYS = {
    'backspace': 8, 'tab': 9, 'enter': 13, 'return': 13, 'esc': 27, 'escape': 27,
    'space': 32, 'pageup': 33, 'pagedown': 34, 'end': 35, 'home': 36, 'left': 37, 'up': 38,
    'right': 39, 'down': 40, 'insert': 45, 'delete': 46, 'forwarddelete': 46,
    **{f'f{i}': 111 + i for i in range(1, 13)},
    **{ch.lower(): ord(ch) for ch in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'},
    # The US keyboard's punctuation keys (VK_OEM_*), as on the Mac: cmd+/ ctrl+- ctrl+= ctrl+, …
    ';': 0xBA, '=': 0xBB, ',': 0xBC, '-': 0xBD, '.': 0xBE, '/': 0xBF, '`': 0xC0, '[': 0xDB, '\\': 0xDC, ']': 0xDD, "'": 0xDE,
}
# cmd/command mean Ctrl, so a Mac shortcut (cmd+c, cmd+v, cmd+l, cmd+shift+t) does the same on Windows; win is the Windows key.
WIN_MODS = {'shift': 16, 'ctrl': 17, 'control': 17, 'cmd': 17, 'command': 17, 'alt': 18, 'option': 18, 'opt': 18,
            'win': 91, 'windows': 91, 'meta': 91, 'super': 91}
WIN_EXTENDED = {33, 34, 35, 36, 37, 38, 39, 40, 45, 46, 91}  # KEYEVENTF_EXTENDEDKEY: else the numeric keypad's keys


def win_key(vk, *, scan=0, flags=0):
    win_input(key=(vk, scan, flags))
    win_input(key=(vk, scan, flags | 2))


def win_parse_keys(combo):
    """'cmd+shift+t' -> (vk, [modifier vks]). ValueError for an unknown key, with the keys there are."""
    parts = [x.strip().lower() for x in str(combo).replace(' ', '').split('+') if x.strip()]
    if not parts: raise ValueError('no key')
    if str(combo).replace(' ', '').endswith('++'): parts.append('=')  # 'ctrl++': the + key is = with Shift; zoom in works either way
    *mods, key = parts
    if key not in WIN_KEYS:
        raise ValueError(f'unknown key {key!r} (keys: letters, digits, enter, tab, esc, space, backspace, delete, arrows, home, end, '
                         'pageup, pagedown, insert, f1-f12, ; = , - . / ` [ \\ ] \')')
    vks = []
    for m in mods:
        if m not in WIN_MODS: raise ValueError(f'unknown modifier {m!r} (ctrl or cmd, shift, alt or option, win)')
        vks.append(WIN_MODS[m])
    return WIN_KEYS[key], list(dict.fromkeys(vks))


def win_shortcut(combo):
    key, mods = win_parse_keys(combo)
    pressed = []
    try:
        for m in mods:
            win_input(key=(m, 0, int(m in WIN_EXTENDED)))
            pressed.append(m)
        win_key(key, flags=int(key in WIN_EXTENDED))
    finally:
        for m in reversed(pressed):
            win_input(key=(m, 0, 2 | int(m in WIN_EXTENDED)))


def win_type(text):
    """Text as Unicode key events (any language, emoji); line breaks and tabs as the Enter and Tab keys, as apps expect."""
    for i, line in enumerate(text.replace('\r\n', '\n').replace('\r', '\n').split('\n')):
        if i: win_key(13)
        for j, part in enumerate(line.split('\t')):
            if j: win_key(9)
            data = part.encode('utf-16-le')
            for n in range(0, len(data), 2):
                win_key(0, scan=int.from_bytes(data[n:n + 2], 'little'), flags=4)  # KEYEVENTF_UNICODE


def win_abs(p):
    """A primary-display pixel as SendInput's absolute coordinates: 0-65535 across the virtual desktop."""
    user = win_user32()
    vx, vy, vw, vh = (user.GetSystemMetrics(i) for i in (76, 77, 78, 79))
    return round((p[0] - vx) * 65535 / max(vw - 1, 1)), round((p[1] - vy) * 65535 / max(vh - 1, 1))


WIN_ABS = 0x8000 | 0x4000  # MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK


def win_elevated(pid):
    """True when that process runs as administrator, None when Windows does not say. A process of this person's session
    that refuses to show its token to this (not administrator) one runs as administrator: Windows guards elevated tokens."""
    from ctypes.wintypes import DWORD, HANDLE
    k32, adv = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('advapi32', use_last_error=True)
    k32.OpenProcess.restype = HANDLE
    k32.OpenProcess.argtypes = [DWORD, ctypes.c_bool, DWORD]
    k32.CloseHandle.argtypes = [HANDLE]
    k32.ProcessIdToSessionId.argtypes = [DWORD, ctypes.POINTER(DWORD)]
    adv.OpenProcessToken.argtypes = [HANDLE, DWORD, ctypes.POINTER(HANDLE)]
    adv.GetTokenInformation.argtypes = [HANDLE, ctypes.c_int, ctypes.c_void_p, DWORD, ctypes.POINTER(DWORD)]
    process = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process: return None
    token = HANDLE()
    try:
        if not adv.OpenProcessToken(process, 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
            if ctypes.get_last_error() != 5: return None
            theirs, mine = DWORD(), DWORD()
            if not (k32.ProcessIdToSessionId(pid, ctypes.byref(theirs)) and k32.ProcessIdToSessionId(os.getpid(), ctypes.byref(mine))): return None
            return True if theirs.value == mine.value and mine.value else None  # session 0: services, not the person's apps
        try:
            value, size = DWORD(), DWORD()
            if not adv.GetTokenInformation(token, 20, ctypes.byref(value), ctypes.sizeof(value), ctypes.byref(size)): return None
            return bool(value.value)  # TokenElevation
        finally: k32.CloseHandle(token)
    finally: k32.CloseHandle(process)


def win_session():
    """Only describe the session hosting this process. Never attach to another desktop."""
    from ctypes.wintypes import DWORD, HANDLE
    try:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        session = DWORD()
        if not kernel.ProcessIdToSessionId(os.getpid(), ctypes.byref(session)): return 'unknown'
        kernel.WTSGetActiveConsoleSessionId.restype = DWORD
        if session.value == kernel.WTSGetActiveConsoleSessionId(): return 'console'
        wts = ctypes.WinDLL('wtsapi32', use_last_error=True)
        ptr, size = ctypes.c_void_p(), DWORD()
        if not wts.WTSQuerySessionInformationW(HANDLE(), session, 8, ctypes.byref(ptr), ctypes.byref(size)):
            return 'unknown'
        try:
            if size.value < 4 or not ptr.value: return 'unknown'
            return 'rdp' if DWORD.from_address(ptr.value).value == 0 else 'disconnected'
        finally: wts.WTSFreeMemory(ptr)
    except (AttributeError, OSError): return 'unknown'


def win_check_desktop():
    if win_session() == 'disconnected':
        raise PermissionError('RDP is disconnected. Reconnect to the same session and use Unattended VPS in Palverse Agent before leaving.')
    from ctypes.wintypes import DWORD, HANDLE
    user = win_user32()
    user.OpenInputDesktop.restype = HANDLE
    user.OpenInputDesktop.argtypes = [DWORD, ctypes.c_bool, DWORD]
    user.CloseDesktop.argtypes = [HANDLE]
    user.GetUserObjectInformationW.argtypes = [HANDLE, ctypes.c_int, ctypes.c_void_p, DWORD, ctypes.POINTER(DWORD)]
    locked = 'This Windows computer is locked or shows a secure screen (sign-in or an administrator prompt), where Windows ' \
             'does not allow desktop access: the person must unlock it (or answer the prompt) first; then ask again'
    desk = user.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
    if not desk:
        if ctypes.get_last_error() == 5: raise PermissionError(locked)  # access denied: the Winlogon desktop
    else:
        try:
            name, size = ctypes.create_unicode_buffer(64), DWORD()
            if user.GetUserObjectInformationW(desk, 2, name, ctypes.sizeof(name), ctypes.byref(size)) and name.value.lower() != 'default':
                raise PermissionError(locked)
        finally: user.CloseDesktop(desk)
    return user


def win_check_input(at=None):
    """Like macOS's Accessibility check before the mouse and keyboard: say why Windows would drop the input, instead of
    acting into nothing. Windows ignores injected input while it is locked (or shows a UAC prompt), and silently drops it
    into a window of a program that runs as administrator when this agent does not (UIPI)."""
    from ctypes.wintypes import DWORD, HANDLE, POINT
    user = win_check_desktop()
    user.WindowFromPoint.restype = user.GetForegroundWindow.restype = user.GetAncestor.restype = HANDLE
    user.WindowFromPoint.argtypes = [POINT]
    user.GetAncestor.argtypes = [HANDLE, ctypes.c_uint]
    user.GetWindowThreadProcessId.argtypes = [HANDLE, ctypes.POINTER(DWORD)]
    user.GetWindowTextW.argtypes = [HANDLE, ctypes.c_wchar_p, ctypes.c_int]
    window = user.WindowFromPoint(POINT(*at)) if at else user.GetForegroundWindow()
    if not window: return
    window = user.GetAncestor(window, 2) or window  # GA_ROOT: the top-level window
    pid = DWORD()
    user.GetWindowThreadProcessId(window, ctypes.byref(pid))
    if not pid.value or pid.value == os.getpid() or ctypes.windll.shell32.IsUserAnAdmin(): return
    if win_elevated(pid.value):
        title = ctypes.create_unicode_buffer(256)
        user.GetWindowTextW(window, title, len(title))
        raise PermissionError(f'“{title.value or "That window"}” runs as administrator, and Windows does not let Palverse Agent '
                              '(not administrator) click or type in it: ask the person to do this step themselves, or to start '
                              'Palverse Agent as administrator; then ask again')


def win_find_app(name):
    """An app by the name a person sees ("Google Chrome", "Zalo", "Excel", "notepad"), like macOS's open -a: a path, a
    program on PATH or in App Paths, a Start menu shortcut, or a Start menu app (Store apps too). (kind, target) or None."""
    import shutil, winreg
    if Path(name).expanduser().is_file(): return 'file', str(Path(name).expanduser())
    if (found := shutil.which(name)) or (found := shutil.which(name + '.exe')): return 'file', found
    exe = name if name.lower().endswith('.exe') else name + '.exe'
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, rf'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}') as k:
                if (found := winreg.QueryValue(k, None).strip('"')) and Path(found).is_file(): return 'file', found
        except OSError: pass
    want = re.sub(r'\s+', ' ', name.lower().removesuffix('.exe').removesuffix('.app')).strip()

    def best(names):
        """The closest Start menu name: the same, then one that contains the request, then one the request contains."""
        names = [n for n in names if 'uninstall' not in n.lower()]
        low = {n: n.lower() for n in names}
        whole = re.compile(rf'\b{re.escape(want)}\b')  # "word" finds "Word 2013" before "WordPad"
        for test, pick in ((lambda s: s == want, min), (lambda s: whole.search(s), min), (lambda s: want in s, min),
                           (lambda s: len(s) >= 4 and s in want, max)):
            if (hits := [n for n in names if test(low[n])]): return pick(hits, key=len)
        return None

    links = {}
    for base in (os.environ.get('APPDATA'), os.environ.get('PROGRAMDATA')):
        folder = Path(base or '') / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs'
        if base and folder.is_dir():
            for f in folder.rglob('*.lnk'): links.setdefault(f.stem, str(f))
    if (hit := best(links)): return 'file', links[hit]
    try:  # Store apps (and everything else in Start) have no shortcut file: ask the Start menu itself
        r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command',
                            '[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        apps = json.loads(r.stdout or '[]')
        apps = {a['Name']: a['AppID'] for a in (apps if isinstance(apps, list) else [apps]) if a.get('Name') and a.get('AppID')}
    except (OSError, ValueError, subprocess.TimeoutExpired): apps = {}
    if (hit := best(apps)): return 'appid', apps[hit]
    if want.startswith('microsoft ') and len(want) > len('microsoft '):  # the Mac's "Microsoft Excel" is "Excel" or "Excel 2016" in Start
        return win_find_app(want.removeprefix('microsoft '))
    return None


def win_screen():
    user = win_user32()
    return {'width': user.GetSystemMetrics(0), 'height': user.GetSystemMetrics(1), 'scale': 1,
            'mouse': list(win_mouse()), 'app': front_app()}


def video_available():
    return bool(WIN and APP and Path(__file__).with_name('desktop_rtc.py').is_file())


def viewer_video(c, job):
    # A single screenshot approval is never an approval for continuous video.
    who = job['staff_name']
    automatic = c.get('mode') == 'auto'
    if not video_available() or (not automatic and SESSIONS.get(who, 0) <= time.time()):
        return {}
    import desktop_rtc

    def authorized():
        if STATE['paused'] or STATE.get('stopped_until', 0) > time.time():
            return False
        if automatic: return True
        if SESSIONS.get(who, 0) <= time.time(): return False
        x, y = win_mouse()
        if 0 <= x <= CORNER and 0 <= y <= CORNER:
            SESSIONS.pop(who, None)
            return False
        return True

    def check():
        user = win_check_desktop()
        return user.GetSystemMetrics(0), user.GetSystemMetrics(1)

    def lease():
        current = load()
        if current.get('token') != c.get('token') or current.get('mode') != c.get('mode') or not authorized():
            return False
        status, data = call(c, 'POST', '/api/device/video', {'id': job['id']}, timeout=2)
        if status != 200 or not data.get('active'): return False
        win_overlay('display')
        return True

    return desktop_rtc.start(job['args'], authorized, check, win_mouse, lease)


def win_desktop(k, a):
    if k == 'screen':
        win_overlay('display')
        return win_screen()
    if k == 'screenshot':
        if not APP:
            raise RuntimeError('Screenshots need the Palverse Agent Windows app; this computer runs the command-line version.')
        win_check_desktop()
        win_overlay('display')
        if a.get('viewer') and video_available():
            try:
                import desktop_rtc
                info = win_screen()
                data = desktop_rtc.jpeg(info['width'], info['height'])
                return {'name': 'screen.jpg', 'size': len(data), 'data': base64.b64encode(data).decode(), **info}
            except Exception as exc:
                say('In-process screenshot unavailable: ' + type(exc).__name__)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'screen.jpg'  # JPEG: a fraction of a PNG's size, so it uploads over slow links
            result = subprocess.run([APP, '--capture', str(p)], timeout=30)
            if result.returncode:
                detail = p.with_suffix('.jpg.error')
                if detail.is_file():
                    raise RuntimeError(detail.read_text(encoding='utf-8-sig')[:450])
                if result.returncode == 3:
                    raise RuntimeError('Cannot write screenshot diagnostics. Check the Windows temporary folder and free disk space.')
                raise RuntimeError(f'Windows capture helper exited with code 0x{result.returncode & 0xffffffff:08X}. '
                                   'Check Windows Event Viewer > Windows Logs > Application for the .NET Runtime error.')
            data = p.read_bytes()
        return {'name': 'screen.jpg', 'size': len(data), 'data': base64.b64encode(data).decode(), **win_screen()}
    if k == 'move':
        win_check_input(win_point(a))
        return {'moved': win_move(a)}
    if k == 'click':
        button = a.get('button') or 'left'
        if button not in ('left', 'right'):
            raise ValueError('button must be left or right')
        win_check_input(win_point(a))
        p = win_move(a)
        down, up = (2, 4) if button == 'left' else (8, 16)
        double = bool(a.get('double'))
        # Move and click in one batch: another program moving the mouse in between (remote control software such as
        # UltraViewer, or the person) cannot send the click elsewhere.
        at = win_abs(p)
        win_input(mice=[(*at, 0, 0x0001 | WIN_ABS)] + [(*at, 0, f | WIN_ABS) for _ in range(2 if double else 1) for f in (down, up)])
        return {'clicked': p, 'button': button, 'double': double}
    if k == 'drag':
        p, q = win_point(a), win_point(a, 'x2', 'y2')
        win_check_input(p)
        win_move(a)
        # Real mouse-move events with the button held (as the Mac sends drag events): apps see a drag, not a jump.
        win_input(mice=[(*win_abs(p), 0, 0x0001 | WIN_ABS), (*win_abs(p), 0, 0x0002 | WIN_ABS)])
        last = p
        try:
            for i in range(1, 11):
                last = [round(p[0] + (q[0] - p[0]) * i / 10), round(p[1] + (q[1] - p[1]) * i / 10)]
                win_input(mice=[(*win_abs(last), 0, 0x0001 | WIN_ABS)])
                win_overlay('cursor', last)
                time.sleep(0.02)
        finally:
            win_input(mice=[(*win_abs(last), 0, 0x0004 | WIN_ABS)])
        return {'dragged': [p, q]}
    if k == 'scroll':
        dy, dx = (max(-50, min(50, int(a.get(n) or 0))) for n in ('dy', 'dx'))  # lines; dy > 0 = up, as on the Mac
        if a.get('x') is not None:
            win_check_input(win_point(a))
            win_move(a)
        else:
            win_check_input(win_mouse())
            win_overlay('foreground')
        if dy: win_input(mouse=(120 * dy, 0x0800))
        if dx: win_input(mouse=(120 * dx, 0x1000))
        return {'scrolled': {'dy': dy, 'dx': dx}}
    if k == 'type':
        value = str(a.get('text') or '')[:2000]
        win_check_input()
        win_overlay('foreground')
        win_type(value)
        return {'typed': len(value)}
    if k == 'key':
        combo = str(a.get('keys') or '')
        win_parse_keys(combo)  # an unknown key fails before anything is pressed
        win_check_input()
        win_overlay('foreground')
        win_shortcut(combo)
        return {'pressed': combo}
    target = str(a.get('app') or a.get('url') or '').strip()
    if not target:
        raise ValueError('give an app name or a URL')
    if a.get('url'):
        if not target.startswith(('http://', 'https://')):
            raise ValueError('only http(s) links')
        os.startfile(target)
    else:
        found = win_find_app(target)
        if not found:
            raise FileNotFoundError(f'no app called {target!r} on this computer (not in the Start menu or on PATH): '
                                    'use the name the Start menu shows, or ask the person which app to use')
        if found[0] == 'appid':
            subprocess.Popen(['explorer.exe', 'shell:AppsFolder\\' + found[1]])
        else:
            os.startfile(found[1])
    time.sleep(1.5)  # as on the Mac: the window has appeared when the agent looks next
    win_overlay('foreground')
    return {'opened': target, 'app': front_app()}


def roots(c): return [Path(p).expanduser().resolve() for p in (c.get('folders') or [str(Path.home() / 'Palverse')])]


def inside(c, p):
    """A path inside one of the allowed folders (relative paths start in the first one)."""
    rs = roots(c)
    f = Path(p).expanduser()
    f = (f if f.is_absolute() else rs[0] / f).resolve()
    if not any(f == r or r in f.parents for r in rs):
        raise PermissionError(f'{f} is outside the allowed folders ({", ".join(map(str, rs))}). The person can add one with: palverse_agent.py folders add PATH')
    return f


# Only owner CLI jobs delivered by /next carry this top-level session identifier.
# The worker processes one approved job at a time. No socket or listener is opened.
SHELL_IDLE = 600
_shells = {}
_shell_lock = threading.Lock()


def end_shell(key, expected=None):
    with _shell_lock:
        entry = _shells.get(key)
        if not entry or (expected is not None and entry is not expected): return
        _shells.pop(key, None)
    proc, timer = entry
    if timer: timer.cancel()
    try: os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError: pass
    except PermissionError:
        if proc.poll() is None: proc.kill()
    proc.wait()
    proc.stdin.close()
    proc.stdout.close()


def end_shells():
    for key in list(_shells): end_shell(key)


def shell_turn(c, job):
    """One submitted command in a paired Linux service's owner terminal."""
    import select, shlex
    a = job['args']
    key = (c.get('token'), job['terminal'])
    if job.get('terminal_close'):
        end_shell(key)
        return {'closed': True}
    cwd = roots(c)[0]
    with _shell_lock: existing = _shells.pop(key, None)
    if not existing:
        if job.get('terminal_resume'):
            return {'closed': True, 'stderr': 'Session ended. Reopen the terminal. This command did not run.'}
        if len(_shells) >= 4: raise RuntimeError('Close an unused terminal first.')
        cwd.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(['/bin/sh', '-l'], cwd=cwd, start_new_session=True, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
    else:
        proc, timer = existing
        if timer: timer.cancel()
    with _shell_lock: _shells[key] = (proc, None)
    try:
        timeout = min(RUN_TIMEOUT_MAX, max(1, int(a.get('timeout', 120))))
        deadline = time.monotonic() + timeout
        # Quoting the whole submission keeps multiline syntax together. Commands
        # cannot consume future submissions from the shell's input stream.
        marker = _secrets.token_hex(16)
        script = "command eval " + shlex.quote(a['command']) + " </dev/null\n"
        script += "command printf '\\000" + marker + "%s\\000%s\\000' \"$?\" \"$PWD\"\n"
        pending = memoryview(script.encode())
        data = bytearray()
        tag = b'\0' + marker.encode()
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                end_shell(key)
                return {'closed': True, 'timeout': True, 'stderr': 'Command timed out. Session closed.'}
            readable, writable, _ = select.select([proc.stdout], [proc.stdin] if pending else [], [], left)
            if writable: pending = pending[os.write(proc.stdin.fileno(), pending[:4096]):]
            if not readable: continue
            chunk = os.read(proc.stdout.fileno(), 65536)
            if not chunk:
                end_shell(key)
                return {'closed': True, 'exit': proc.returncode, 'stdout': data.decode(errors='replace')}
            data.extend(chunk)
            if len(data) > OUT_MAX * 4 + 8192: del data[:-OUT_MAX * 4 - 8192]
            start = data.rfind(tag)
            if start < 0: continue
            fields = data[start + len(tag):].split(b'\0', 2)
            if len(fields) < 3: continue
            result = {'exit': int(fields[0]), 'stdout': data[:start].decode(errors='replace')[-OUT_MAX:],
                      'cwd': str(cwd), 'next_cwd': fields[1].decode(errors='replace')}
            timer = threading.Timer(SHELL_IDLE, lambda: end_shell(key, idle))
            with _shell_lock: idle = _shells[key] = (proc, timer)
            timer.daemon = True
            timer.start()
            return result
    except BaseException:
        end_shell(key)
        raise


def do(c, job):
    k, a = job['kind'], job.get('args') or {}
    if k == 'info':
        return {'os': platform.platform(), 'host': socket.gethostname(), 'user': getpass.getuser(), 'folders': [str(r) for r in roots(c)],
                'mode': c.get('mode', 'ask'), 'version': VERSION}
    if MAC and k in CONTROL and c.get('remote_control') is not True:
        raise PermissionError(REMOTE_DISABLED)
    if WIN and k in CONTROL:
        return win_desktop(k, a)
    if k == 'run':
        cmd = str(a.get('command') or '')
        if not cmd.strip(): raise ValueError('no command')
        t = max(1, min(int(a.get('timeout') or 120), RUN_TIMEOUT_MAX))
        cwd = roots(c)[0]; cwd.mkdir(parents=True, exist_ok=True)
        shell = os.environ.get('COMSPEC', r'C:\Windows\System32\cmd.exe') if WIN else None
        argv = f'"{shell}" /d /s /c "{cmd}"' if WIN else ['/bin/zsh' if MAC else '/bin/sh', '-lc', cmd]
        try: r = subprocess.run(argv, executable=shell, cwd=cwd, capture_output=True, text=True, errors='replace', timeout=t,
                                creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
        except subprocess.TimeoutExpired as e:
            return {'exit': None, 'timeout': True, 'stdout': (e.stdout or '')[-OUT_MAX:] if isinstance(e.stdout, str) else '', 'stderr': f'stopped after {t} s'}
        return {'exit': r.returncode, 'stdout': r.stdout[-OUT_MAX:], 'stderr': r.stderr[-OUT_MAX:], 'cwd': str(cwd)}
    if k == 'ls':
        f = inside(c, a.get('path') or '.')
        if not f.is_dir(): raise FileNotFoundError(f'{f} is not a folder')
        out = []
        for e in sorted(f.iterdir(), key=lambda x: x.name.lower())[:500]:
            try: st = e.stat(); out.append({'name': e.name, 'dir': e.is_dir(), 'size': st.st_size, 'modified': int(st.st_mtime)})
            except OSError: pass
        return {'path': str(f), 'entries': out}
    if k == 'read':
        f = inside(c, a.get('path') or '')
        if not f.is_file(): raise FileNotFoundError(f'{f} is not a file')
        if f.stat().st_size > READ_MAX: raise ValueError(f'{f.name} is larger than {READ_MAX // 1048576} MB')
        return {'path': str(f), 'name': f.name, 'size': f.stat().st_size, 'data': base64.b64encode(f.read_bytes()).decode()}
    if k == 'write':
        f = inside(c, a.get('path') or '')
        if f.exists() and not a.get('overwrite'): raise FileExistsError(f'{f} exists (ask with overwrite to replace it)')
        f.parent.mkdir(parents=True, exist_ok=True)
        data = base64.b64decode(str(a.get('data') or ''), validate=True)
        f.write_bytes(data)
        return {'path': str(f), 'size': len(data)}
    if k == 'screenshot':
        if not MAC: raise NotImplementedError('screenshots work on macOS and Windows')
        if not permissions().get('screen'):
            raise PermissionError('Allow Screen Recording in Settings → Remote Control before taking a screenshot.')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'screen.png'
            if os.environ.get('PALVERSE_OVERLAY_CHANNEL'): overlay('capture'); time.sleep(0.25)  # the app hides the overlay for the picture
            r = subprocess.run(['screencapture', '-x', '-t', 'png', str(p)], capture_output=True, text=True, timeout=30)
            if r.returncode or not p.is_file() or p.stat().st_size < 1000:
                raise PermissionError(f'macOS refused the screenshot: the person must switch on “{listed_as()}” in System Settings → '
                                      f'Privacy & Security → Screen Recording, then quit and reopen {listed_as()}')
            overlay('display')
            s = screen_info()  # scaled to the screen's points: a pixel in the picture = a point to click
            subprocess.run(['sips', '--resampleWidth', str(s['width']), str(p)], capture_output=True, timeout=30)
            return {'name': 'screen.png', 'size': p.stat().st_size, 'data': base64.b64encode(p.read_bytes()).decode(), **s,
                    'mouse': [round(v) for v in mouse_at()], 'app': front_app()}
    if k == 'screen': return {**screen_info(), 'mouse': [round(v) for v in mouse_at()], 'app': front_app()}
    if k in ('click', 'move', 'drag', 'scroll', 'type', 'key'):
        can_control()
        if k == 'click': return click(a)
        if k == 'move': g, _ = cg(); p = point(a); overlay('point', [round(p.x), round(p.y)]); _post(g.CGEventCreateMouseEvent(None, 5, p, 0)); return {'moved': [p.x, p.y]}
        if k == 'drag': return drag(a)
        if k == 'scroll': return scroll(a)
        overlay('foreground')
        if k == 'type': return type_text(a.get('text') or '')
        return press(a.get('keys') or '')
    if k == 'open':
        target = str(a.get('app') or a.get('url') or '')
        if not target: raise ValueError('give an app name or a URL')
        argv = ['open', target] if a.get('url') else ['open', '-a', target]
        if a.get('url') and not target.startswith(('http://', 'https://')): raise ValueError('only http(s) links')
        r = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        if r.returncode: raise RuntimeError(r.stderr.strip() or f'could not open {target}')
        time.sleep(1.5); overlay('foreground'); return {'opened': target, 'app': front_app()}
    raise ValueError(f'unknown action {k} (update the Palverse desktop agent)')


def front_app():
    if WIN:
        user = win_user32()
        user.GetForegroundWindow.restype = ctypes.c_void_p
        user.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        title = ctypes.create_unicode_buffer(512)
        user.GetWindowTextW(user.GetForegroundWindow(), title, len(title))
        return title.value or None
    if not MAC: return None
    try: return osa('tell application "System Events" to get name of first application process whose frontmost is true').stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired): return None


def allowed(c, job):
    """Ask, or use that agent's running session ("Allow N min": every kind of action). The mouse in the top-left corner ends it."""
    if c.get('mode', 'ask') == 'auto' or job['kind'] == 'info': return True
    who, minutes = job.get('staff_name') or 'agent', int(c.get('session_min') or SESSION_MIN)
    if SESSIONS.get(who, 0) > time.time():
        try: x, y = mouse_at()
        except Exception: x, y = 999, 999
        if 0 <= x <= CORNER and 0 <= y <= CORNER:
            SESSIONS.pop(who, None); say(f'  session of {who} stopped (mouse in the top-left corner)'); notify(f'Stopped: {who} no longer controls this computer')
        else: return True
    a = ask(job, minutes)
    if a == 'session': SESSIONS[who] = time.time() + minutes * 60; notify(f'{who} may use this computer for {minutes} minutes without asking. Top-left corner = stop.')
    return bool(a)


def chrome_fetch(args):
    helper = Path(__file__).with_name('remote_chrome.py')
    payload = json.dumps({'url': args.get('url'), 'screenshot': args.get('screenshot') is True})
    # A deadline covers DNS, TLS, Playwright and its Chrome subprocesses together.
    with subprocess.Popen([sys.executable, str(helper)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, start_new_session=True) as browser:
        try:
            output, _ = browser.communicate(payload, timeout=45)
        except subprocess.TimeoutExpired:
            try: os.killpg(browser.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            browser.communicate()
            raise TimeoutError('Remote Chrome timed out.') from None
    if browser.returncode:
        raise RuntimeError('Remote Chrome stopped unexpectedly. Check the service journal.')
    result = json.loads(output)
    if 'error' in result:
        raise RuntimeError(result['error'])
    return result


LOCAL_BROWSERS = {}
LOCAL_BROWSER_IDLE = 300
LOCAL_BRAIN_TYPES = {'codex': 'codex', 'claude_code': 'claude'}


def local_binary(name):
    import shutil
    executable = shutil.which(name + '.exe' if WIN else name)
    if not executable and not WIN:
        for directory in (Path.home() / '.local/bin', Path.home() / '.npm-global/bin', Path('/opt/homebrew/bin'), Path('/usr/local/bin')):
            candidate = directory / name
            if candidate.is_file() and os.access(candidate, os.X_OK):
                executable = str(candidate)
                break
    if not executable:
        raise RuntimeError(f'Install {name} and make its executable available to Palverse Agent on this computer.')
    return str(Path(executable).absolute())


def chrome_driver():
    import io, plistlib, zipfile
    if not (MAC or WIN):
        return local_binary('chromedriver')
    if MAC:
        app = Path('Google Chrome.app/Contents/Info.plist')
        for root in (Path('/Applications'), Path.home() / 'Applications'):
            try:
                with (root / app).open('rb') as f:
                    version = plistlib.load(f)['CFBundleShortVersionString']
                break
            except FileNotFoundError:
                continue
        else:
            raise RuntimeError('Install Google Chrome before enabling Remote Chrome.')
        target = 'mac-arm64' if platform.machine() == 'arm64' else 'mac-x64'
    else:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r'Software\Google\Chrome\BLBeacon') as key:
                    version = winreg.QueryValueEx(key, 'version')[0]
                break
            except FileNotFoundError:
                continue
        else:
            try:
                return local_binary('chromedriver')
            except RuntimeError:
                raise RuntimeError('Open Google Chrome once before enabling Remote Chrome.') from None
        target = 'win64' if platform.machine().lower() in ('amd64', 'arm64') else 'win32'
    if not re.fullmatch(r'\d+\.\d+\.\d+\.\d+', version):
        raise RuntimeError('Could not determine the installed Chrome version.')
    build = version.rsplit('.', 1)[0]
    executable = 'chromedriver.exe' if WIN else 'chromedriver'
    driver = private_dir('drivers', target, build) / executable
    if driver.is_file():
        return str(driver)
    try:
        installed = local_binary('chromedriver')
        found = subprocess.run([installed, '--version'], capture_output=True, text=True, timeout=3)
        if found.stdout.startswith(f'ChromeDriver {build}.'):
            return installed
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        pass
    try:
        with urllib.request.urlopen('https://googlechromelabs.github.io/chrome-for-testing/latest-patch-versions-per-build.json', timeout=10) as response:
            latest = json.loads(response.read(4_000_000))['builds'][build]['version']
        if not re.fullmatch(re.escape(build) + r'\.\d+', latest):
            raise ValueError('Invalid ChromeDriver build')
        url = f'https://storage.googleapis.com/chrome-for-testing-public/{latest}/{target}/chromedriver-{target}.zip'
        with urllib.request.urlopen(url, timeout=20) as response:
            raw = response.read(32_000_001)
        if len(raw) > 32_000_000:
            raise ValueError('ChromeDriver archive too large')
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            member = archive.getinfo(f'chromedriver-{target}/{executable}')
            if member.file_size > 64_000_000:
                raise ValueError('ChromeDriver executable too large')
            with tempfile.NamedTemporaryFile(dir=driver.parent, delete=False) as staged:
                temp = Path(staged.name)
                try:
                    staged.write(archive.read(member))
                    staged.close()
                    temp.chmod(0o700)
                    temp.replace(driver)
                finally:
                    temp.unlink(missing_ok=True)
        return str(driver)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        raise RuntimeError('Could not download ChromeDriver for this Chrome version. Update Chrome and try again.') from None


def private_dir(*parts):
    path = CONF.parent.joinpath(*parts)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def local_brain_env(instance):
    folder = private_dir('brains', instance['id'])
    env = {key: os.environ[key] for key in ('HOME', 'PATH', 'LANG', 'USERPROFILE', 'SystemRoot', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP')
           if key in os.environ}
    env['PATH'] = str(Path(local_binary(LOCAL_BRAIN_TYPES[instance['type']])).parent) + os.pathsep + env.get('PATH', os.defpath)
    env['CLAUDE_CONFIG_DIR' if instance['type'] == 'claude_code' else 'CODEX_HOME'] = str(folder)
    return env


def local_brain(c, args, remaining):
    instance = next((b for b in c.get('local_brains', []) if b['id'] == args.get('id')), None)
    if not instance:
        raise RuntimeError('This Brain was removed on the paired computer.')
    claude = instance['type'] == 'claude_code'
    binary = local_binary(LOCAL_BRAIN_TYPES[instance['type']])
    options = (['-p', '--output-format', 'json', '--no-session-persistence', '--tools', '', '--strict-mcp-config',
                '--setting-sources', '', '--no-chrome'] if claude else
               ['exec', '--json', '--ephemeral', '--ignore-user-config', '--ignore-rules', '--sandbox', 'read-only',
                '--disable', 'shell_tool', '--disable', 'unified_exec', '--skip-git-repo-check', '-'])
    with tempfile.TemporaryDirectory() as directory:
        proc = subprocess.run([binary, *options], input=args['prompt'], text=True, capture_output=True,
                              cwd=directory, env=local_brain_env(instance), timeout=remaining, encoding='utf-8', errors='replace')
    if proc.returncode:
        raise RuntimeError('The local Brain failed. Check its CLI installation and sign-in on the paired computer.')
    try:
        if claude:
            result = json.loads(proc.stdout)
            reply = result.get('result') if not result.get('is_error') else None
        else:
            events = (json.loads(line) for line in proc.stdout.splitlines() if line.strip())
            messages = [e['item']['text'] for e in events if e.get('type') == 'item.completed'
                        and e.get('item', {}).get('type') == 'agent_message']
            reply = messages[-1] if messages else None
    except (ValueError, TypeError, AttributeError, KeyError):
        reply = None
    if not isinstance(reply, str) or not reply.strip():
        raise RuntimeError('The local Brain returned no reply. Check its CLI sign-in.')
    return {'reply': reply[:24000]}


def driver_call(browser, method, path, body=None, timeout=15):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(browser['base'] + path, data=data, method=method,
                                     headers={'Content-Type': 'application/json'})
    # The driver's endpoint is loopback even on computers with a system proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            return json.load(response)['value']
    except urllib.error.HTTPError as exc:
        error = json.load(exc).get('value') or {}
        code = error.get('error')
        if code == 'invalid session id':
            close_local_browser(browser['profile'])
        raise RuntimeError(f'Local Chrome could not complete the request ({code or exc.code}).') from None


def close_local_browser(profile):
    browser = LOCAL_BROWSERS.pop(profile, None)
    if not browser:
        return
    proc = browser['process']
    try:
        if browser.get('session') and proc.poll() is None:
            driver_call(browser, 'DELETE', '/session/' + browser['session'], timeout=2)
    except (RuntimeError, OSError, ValueError):
        pass
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def start_local_browser(profile):
    binary = chrome_driver()
    with socket.socket() as port:
        port.bind(('127.0.0.1', 0))
        number = port.getsockname()[1]
    proc = subprocess.Popen([binary, f'--port={number}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    browser = {'base': f'http://127.0.0.1:{number}', 'process': proc, 'profile': profile,
               'id': _secrets.token_hex(16), 'at': time.monotonic()}
    LOCAL_BROWSERS[profile] = browser
    try:
        for _ in range(30):
            if proc.poll() is not None:
                raise RuntimeError('ChromeDriver could not start.')
            try:
                driver_call(browser, 'GET', '/status', timeout=1)
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        else:
            raise RuntimeError('ChromeDriver did not start in time.')
        options = {'browserName': 'chrome', 'timeouts': {'pageLoad': 25000, 'script': 10000},
                   'goog:chromeOptions': {'args': ['--user-data-dir=' + str(private_dir('chrome', profile)),
                                                  '--no-first-run', '--no-default-browser-check']}}
        session = driver_call(browser, 'POST', '/session', {'capabilities': {'alwaysMatch': options}}, timeout=20)
        browser['session'] = session['sessionId']
        return browser
    except BaseException:
        close_local_browser(profile)
        raise


def reap_local_browsers(c):
    for profile, browser in list(LOCAL_BROWSERS.items()):
        if (not c.get('local_chrome') or not c.get('token') or STATE['paused'] or
                browser['process'].poll() is not None or time.monotonic() - browser['at'] >= LOCAL_BROWSER_IDLE):
            close_local_browser(profile)


# Native input (WebDriver actions), as on the agent host (sitebuilder/service/remote_agents.py input_actions).
INPUT_KEYS = {'Enter': '\ue007', 'Tab': '\ue004', 'Escape': '\ue00c', 'Backspace': '\ue003', 'Delete': '\ue017', 'Space': ' ',
              'ArrowUp': '\ue013', 'ArrowDown': '\ue015', 'ArrowLeft': '\ue012', 'ArrowRight': '\ue014',
              'PageUp': '\ue00e', 'PageDown': '\ue00f', 'Home': '\ue011', 'End': '\ue010'}


def input_actions(o):
    kind = o.get('kind') if isinstance(o, dict) else None
    if kind == 'click':
        x, y = o.get('x'), o.get('y')
        if not all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 4000 for v in (x, y)):
            raise ValueError('Send x and y as whole numbers (pixels from the top-left of the screenshot).')
        return [{'type': 'pointer', 'id': 'mouse', 'parameters': {'pointerType': 'mouse'}, 'actions': [
            {'type': 'pointerMove', 'duration': 0, 'origin': 'viewport', 'x': x, 'y': y},
            {'type': 'pointerDown', 'button': 0}, {'type': 'pointerUp', 'button': 0}]}]
    if kind == 'type':
        text = o.get('text')
        if not isinstance(text, str) or not text or len(text) > 2000: raise ValueError('Send the text to type (up to 2,000 characters).')
        return [{'type': 'key', 'id': 'keys', 'actions': [a for c in text for a in ({'type': 'keyDown', 'value': c}, {'type': 'keyUp', 'value': c})]}]
    if kind == 'key':
        k = INPUT_KEYS.get(o.get('key'))
        if not k: raise ValueError('Unknown key. Use one of: ' + ', '.join(INPUT_KEYS) + '.')
        return [{'type': 'key', 'id': 'keys', 'actions': [{'type': 'keyDown', 'value': k}, {'type': 'keyUp', 'value': k}]}]
    raise ValueError("Send kind 'click', 'type' or 'key'.")


def local_chrome(args):
    profile = args['profile']
    if not re.fullmatch(r'pv_[0-9a-f]{32}', profile):
        raise ValueError('Invalid local Chrome profile.')
    method, path, body = args['method'], args['path'], args['body']
    browser = LOCAL_BROWSERS.get(profile)
    if not path and method == 'GET':
        instances = [{'id': browser['id']}] if browser else []
        return {'instances': instances, 'limit': 1, 'total': 1, 'free': int(not browser), 'local': True}
    if not path and method == 'POST':
        if browser:
            browser['at'] = time.monotonic()
            return {'id': browser['id'], 'reused': True}
        if LOCAL_BROWSERS:
            raise RuntimeError('Another agent has a local Chrome window open. Try again after it closes.')
        return {'id': start_local_browser(profile)['id']}
    match = re.fullmatch(r'/([0-9a-f]{32})(?:/(open|text|screenshot|js|input|hold))?', path)
    if not match or not browser or match[1] != browser['id']:
        raise RuntimeError('Local Chrome instance not found. Start a new window.')
    browser['at'] = time.monotonic()
    session = '/session/' + browser['session']

    def send(method, path, body=None, timeout=15):
        return driver_call(browser, method, session + path, body, timeout)

    if method == 'DELETE' and not match[2]:
        close_local_browser(profile)
        return {'ok': True}
    if method == 'POST' and match[2] == 'hold':  # waiting for the person (OTP): push the idle close out by that many minutes
        minutes = min(max(float(body.get('minutes', 15)), 0), 30)
        browser['at'] = time.monotonic() + max(minutes * 60 - LOCAL_BROWSER_IDLE, 0)
    if method == 'POST' and match[2] == 'js':
        return {'result': send('POST', '/execute/sync', {'script': body['script'], 'args': []})}
    if method == 'POST' and match[2] == 'input':
        send('POST', '/actions', {'actions': input_actions(body)}, timeout=30)
        send('DELETE', '/actions')
        time.sleep(1)
    if method == 'POST' and match[2] == 'open':
        url = urlparse(body['url'])
        if url.scheme not in ('http', 'https') or not url.hostname or url.username is not None or url.password is not None:
            raise ValueError('Enter a full HTTP or HTTPS URL.')
        send('POST', '/url', {'url': body['url']}, timeout=30)
    page = {'title': send('GET', '/title'), 'url': send('GET', '/url')}
    if match[2] == 'text':
        text = send('POST', '/execute/sync', {'script': "return document.body?.innerText || ''", 'args': []})
        return page | {'text': text[:50000], 'truncated': len(text) > 50000}
    if match[2] in ('open', 'screenshot', 'input'):
        return page | {'screenshot': send('GET', '/screenshot')}
    if match[2] == 'hold':
        return page
    raise ValueError('Unknown local Chrome request.')


def upload_base(c, url):
    """The address Palverse gives for results (hello's 'upload', e.g. https://agent.palverse.io: not behind Cloudflare, so
    large results upload fast on links where Cloudflare uploads crawl). Only HTTPS on the server's own domain: it gets the token."""
    from urllib.parse import urlsplit
    try: u, s = urlsplit(str(url or '')), urlsplit(c['server'])
    except ValueError: return None
    host, home = (u.hostname or '').lower(), (s.hostname or '').lower()
    ok = u.scheme == 'https' and home and (host == home or host.endswith('.' + home)) and not u.username and u.port in (None, 443)
    return f'https://{host}' if ok else None


def post_result(c, job_id, body):
    """POST a job's result: to the upload address when Palverse gave one, else (or when that fails) to the server."""
    if STATE.get('upload'):
        try:
            code, d = call(c, 'POST', f'/api/device/jobs/{job_id}', body, timeout=120, base=STATE['upload'])
            if code < 500: return code, d
        except OSError as e: say(f"  upload to {STATE['upload']} failed ({e}); trying {c['server']}")
    return call(c, 'POST', f'/api/device/jobs/{job_id}', body, timeout=120)


REMOTE_DISABLED = 'Remote Control is off on this Mac. Enable it in Palverse Agent → Settings → Remote Control.'


def handle(c, job, *, service='desktop'):
    who, what = job.get('staff_name') or 'agent', job.get('summary') or job['kind']
    say(f'{who}: {what}')
    error = None
    if service != 'desktop':
        supported = {'info', 'chrome_fetch'} if service == 'remote-chrome' else HEADLESS_KINDS
        if job['kind'] not in supported:
            error = f'job is unavailable on this {service} service'
        elif job['kind'] != 'info' and c.get('mode') != 'auto':
            error = 'the operator must enable mode auto on this service'
    elif job['kind'] != 'info' and STATE.get('stopped_until', 0) > time.time():
        error = 'the person pressed Stop on the computer: stop working there now and ask them in the chat before you use it again'
    elif MAC and job['kind'] in CONTROL and c.get('remote_control') is not True:
        error = REMOTE_DISABLED
    elif job['kind'] == 'local_brain':
        pass  # Adding a Brain explicitly enables unattended turns for the paired workspace.
    elif job['kind'] == 'viewer_video':
        pass  # viewer_video checks continuous approval without triggering a second prompt
    elif not allowed(c, job):
        error = 'the person denied it on the computer'
    if not error and c.get('token'):
        current = load()
        if STATE['paused'] or current.get('token') != c['token']:
            SESSIONS.pop(who, None)
            error = 'the computer was paused or unpaired'
        elif service != 'desktop' and job['kind'] != 'info' and current.get('mode') != 'auto':
            error = 'the operator must enable mode auto on this service'
        else:
            c = current
    if not error and MAC and job['kind'] in CONTROL and c.get('remote_control') is not True:
        error = REMOTE_DISABLED
    if not error and job['kind'] == 'local_chrome' and not c.get('local_chrome'):
        error = 'Local Remote Chrome is disabled on this computer.'
    if error:
        if service == 'desktop':
            overlay('hide')
        say('  denied')
        remember(who, what, 'denied', error)
        call(c, 'POST', f"/api/device/jobs/{job['id']}", {'status': 'denied', 'error': error})
        return
    try:
        if job['kind'] == 'run' and job.get('terminal'):
            if service != 'headless' or not sys.platform.startswith('linux'): raise PermissionError('Unsupported terminal.')
            res = shell_turn(c, job)
        elif job['kind'] == 'viewer_video':
            res = viewer_video(c, job)
        elif job['kind'] in ('local_brain', 'local_chrome'):
            remaining = (int(job.get('deadline') or 0) / 1000) - time.time()
            if remaining <= 0:
                raise TimeoutError('The local request expired.')
            res = (local_brain(c, job['args'], remaining) if job['kind'] == 'local_brain' else local_chrome(job['args']))
        else:
            res = chrome_fetch(job.get('args') or {}) if service == 'remote-chrome' and job['kind'] == 'chrome_fetch' else do(c, job)
        st, err = 'done', None
    except Exception as e:
        if service == 'desktop' and job['kind'] in CONTROL:
            overlay('hide')
        err = 'The local request timed out.' if isinstance(e, subprocess.TimeoutExpired) else f'{type(e).__name__}: {e}'
        res, st = None, 'failed'
    try: code, _ = post_result(c, job['id'], {'status': st, 'result': res, 'error': err})
    except OSError as e:  # the result did not get through (a slow or broken link): tell Palverse in a few bytes so the agent is not left waiting
        size = len(json.dumps(res)) if res else 0
        res, st, err = None, 'failed', f'the result ({size // 1024} KB) could not be uploaded to Palverse: {e}'
        code, _ = call(c, 'POST', f"/api/device/jobs/{job['id']}", {'status': st, 'result': None, 'error': err}, timeout=30)
    say(f'  {st}' + (f' ({err})' if err else '') + ('' if code == 200 else f' (Palverse answered {code})')); remember(who, what, st, err)
    if service == 'desktop' and (job['kind'] not in CONTROL | {'info'} or st != 'done'): notify(f"{job.get('staff_name') or 'An agent'}: {job.get('summary') or job['kind']} — {st}")  # no note per click


# ---------------------------------------------------------------- the agent's own state (shown on its settings page)
import collections, html as _html, secrets as _secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

STATE = {'status': 'starting', 'error': None, 'paused': False, 'log': collections.deque(maxlen=60), 'since': time.time()}
UI_PORT = 47860
LABEL = 'io.palverse.agent'
PLIST = Path.home() / 'Library' / 'LaunchAgents' / f'{LABEL}.plist'
AS_SERVICE = os.environ.get('PALVERSE_SERVICE') == '1' or os.environ.get('XPC_SERVICE_NAME') == LABEL or os.getppid() == 1  # the login service
APP = os.environ.get('PALVERSE_AGENT_APP')
NATIVE = os.environ.get('PALVERSE_NATIVE') == '1'  # started by the native app: it ends when the app ends


def listed_as():
    """The name macOS shows in Privacy & Security for this program."""
    return 'Palverse Agent' if APP else ('Python' if AS_SERVICE else 'Terminal')


def follow_parent():
    """Native app mode: stop when the app quits or crashes (no orphan copy holding the lock)."""
    if WIN:
        pid = int(os.environ.get('PALVERSE_PARENT_PID') or os.getppid())
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        parent_handle = kernel.OpenProcess(0x00100000, False, pid)
        if not parent_handle:
            raise ctypes.WinError(ctypes.get_last_error())

        def watch_windows():
            kernel.WaitForSingleObject(parent_handle, 0xffffffff)
            kernel.CloseHandle(parent_handle)
            os._exit(0)

        threading.Thread(target=watch_windows, daemon=True).start()
        return
    parent = os.getppid()
    def watch():
        while os.getppid() == parent: time.sleep(2)
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()  # running inside Palverse Agent.app (its launcher): macOS lists "Palverse Agent"


def remember(who, what, status, err=None):
    STATE['log'].appendleft({'t': time.time(), 'who': who, 'what': what, 'status': status, 'error': err})


def pair(code, name=None, server=None):
    """Pair this computer with a code from Palverse. -> the saved config. ValueError when Palverse refuses."""
    c = load(); c['server'] = (server or c.get('server') or DEFAULT_SERVER).rstrip('/'); c.pop('token', None)
    name = (name or '').strip() or socket.gethostname().replace('.local', '')
    st, d = call(c, 'POST', '/api/device/pair', {'code': code.strip(), 'name': name, 'os': platform.platform(terse=True), 'version': VERSION})
    if st != 201: raise ValueError(d.get('error') or f'Palverse answered {st}')
    if c.get('device') != d['device']['id']:
        c.pop('local_brains', None)
        c.pop('local_chrome', None)
    c.pop('remote_control', None)  # Consent belongs to this pairing.
    c.update(token=d['token'], device=d['device']['id'], name=d['device']['name'], mode=c.get('mode', 'ask'))
    c.setdefault('folders', [str(Path.home() / 'Palverse')]); save(c)
    Path(c['folders'][0]).expanduser().mkdir(parents=True, exist_ok=True)
    return c


def local_capabilities(c, service):
    if service == 'headless' and sys.platform.startswith('linux'):
        return {'terminal_sessions': True}
    if service != 'desktop':
        return {}
    return {'local_chrome': c.get('local_chrome') is True, 'local_brains': c.get('local_brains') or [],
            **({'desktop_session': win_session(), 'rtc_video': video_available()} if WIN else {})}


def login_user():  # the account the agent runs as, shown in Palverse's computer list
    try: return getpass.getuser()
    except Exception: return ''


def worker(*, service='desktop'):
    """Ask Palverse for work until stopped. Settings are read again on every round, so the page's changes apply at once."""
    back = 1
    while True:
        c = load()
        reap_local_browsers(c)
        end_shells()
        if not c.get('token'): STATE['status'] = 'not paired'; time.sleep(2); continue
        if _SERVER is not None and not claim_server(server_key(c)):
            STATE.update(status='duplicate', error='Another agent is running for ' + server_key(c))
            time.sleep(2)
            continue
        if STATE['paused']: STATE['status'] = 'paused'; time.sleep(2); continue
        try:
            advertised = local_capabilities(c, service)
            st, hello = call(c, 'POST', '/api/device/hello', {'version': VERSION, 'mode': c.get('mode', 'ask'), 'os': platform.platform(terse=True), 'service': service,
                                                         'root': hasattr(os, 'geteuid') and os.geteuid() == 0, 'user': login_user(), **advertised}, timeout=20)
            STATE['upload'] = upload_base(c, hello.get('upload')) if st == 200 else None
            if st == 401:
                STATE.update(status='removed', error='This computer was removed in Palverse: pair it again.')
                c.pop('token', None); save(c); continue
            STATE.update(status='online', error=None, diagnosis=None)
            paired_token = c['token']
            while not STATE['paused']:
                c = load()
                reap_local_browsers(c)
                if (_SERVER is not None and server_key(c) != _SERVER) or not c.get('token') or c['token'] != paired_token or local_capabilities(c, service) != advertised:
                    break
                st, d = call(c, 'GET', '/api/device/next', timeout=40)
                if st == 401: break
                if st == 200 and d.get('end_terminals'): end_shells()
                if st == 200 and d.get('job'):
                    current = load()
                    if STATE['paused'] or current.get('token') != c['token']:
                        call(c, 'POST', f"/api/device/jobs/{d['job']['id']}",
                             {'status': 'denied', 'error': 'the computer was paused or unpaired'})
                    else:
                        STATE['busy'] = True
                        try: handle(current, d['job'], service=service)
                        finally: STATE['busy'] = False
                elif st not in (200, 204): raise ConnectionError(f'Palverse answered {st}')
                back = 1
        except (OSError, ConnectionError, urllib.error.URLError) as e:
            STATE.update(status='offline', error=f'connection problem ({e}); retrying in {back} s')
            say(STATE['error'])
            if time.time() - (STATE.get('diagnosis') or {}).get('checked', 0) > 60:
                try:
                    STATE['diagnosis'] = diagnose(c)
                    for i in STATE['diagnosis']['issues']: say(f"  {i['title']}. {i['fix']}")
                except Exception as err: say(f'  could not check the connection ({err})')
            time.sleep(back); back = min(back * 2, 60)


# ---------------------------------------------------------------- the login service (LaunchAgent)
def service_installed(): return PLIST.is_file()


def service_install():
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    logf = Path.home() / 'Library' / 'Logs' / 'Palverse Agent.log'
    prog = [APP] if APP else [sys.executable, str(Path(__file__).resolve())]  # the app's launcher keeps macOS's name "Palverse Agent"
    args = ''.join(f'<string>{_html.escape(x)}</string>' for x in prog + ['run', '--no-open'])
    plist = f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
 <key>Label</key><string>{LABEL}</string>
 <key>ProgramArguments</key><array>{args}</array>
 <key>EnvironmentVariables</key><dict><key>PALVERSE_SERVICE</key><string>1</string></dict>
 <key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>ThrottleInterval</key><integer>10</integer>
 <key>StandardOutPath</key><string>{_html.escape(str(logf))}</string><key>StandardErrorPath</key><string>{_html.escape(str(logf))}</string>
</dict></plist>'''
    PLIST.write_text(plist)
    subprocess.run(['launchctl', 'bootout', f'gui/{os.getuid()}/{LABEL}'], capture_output=True)
    r = subprocess.run(['launchctl', 'bootstrap', f'gui/{os.getuid()}', str(PLIST)], capture_output=True, text=True)
    if r.returncode: raise RuntimeError(r.stderr.strip() or 'launchctl refused the service')


def service_remove():
    subprocess.run(['launchctl', 'bootout', f'gui/{os.getuid()}/{LABEL}'], capture_output=True)
    if PLIST.exists(): PLIST.unlink()


# ---------------------------------------------------------------- the settings page (http://127.0.0.1:47860, this computer only)
def permissions():
    if not MAC: return {}
    try:
        g, _ = cg()
        g.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        return {'accessibility': bool(g.CGPreflightPostEventAccess()), 'screen': bool(g.CGPreflightScreenCaptureAccess())}
    except Exception: return {}


def request_permissions(which=('accessibility', 'screen')):
    """Ask macOS for the missing permissions: macOS shows its own prompt and adds this program to the list in System Settings
    (switched off), so the person only flips the switch. macOS never lets a program switch it on by itself."""
    if not MAC: return {}
    g, f = cg(); have = permissions(); asked = []
    if 'accessibility' in which and not have.get('accessibility'):
        try:
            V = ctypes.c_void_p
            key, yes = V.in_dll(g, 'kAXTrustedCheckOptionPrompt'), V.in_dll(f, 'kCFBooleanTrue')
            f.CFDictionaryCreate.restype = V
            f.CFDictionaryCreate.argtypes = [V, ctypes.POINTER(V), ctypes.POINTER(V), ctypes.c_long, V, V]
            ks, vs = (V * 1)(key.value), (V * 1)(yes.value)
            d = f.CFDictionaryCreate(None, ks, vs, 1, ctypes.addressof(ctypes.c_char.in_dll(f, 'kCFTypeDictionaryKeyCallBacks')),
                                     ctypes.addressof(ctypes.c_char.in_dll(f, 'kCFTypeDictionaryValueCallBacks')))
            g.AXIsProcessTrustedWithOptions.restype, g.AXIsProcessTrustedWithOptions.argtypes = ctypes.c_bool, [V]
            g.AXIsProcessTrustedWithOptions(d); f.CFRelease(d)
        except (ValueError, AttributeError, OSError): g.CGRequestPostEventAccess()
        asked.append('accessibility')
    if 'screen' in which and not have.get('screen'):
        g.CGRequestScreenCaptureAccess.restype = ctypes.c_bool; g.CGRequestScreenCaptureAccess(); asked.append('screen')
    return asked


def python_app():
    """The app macOS shows in Privacy & Security for this program (python.org: …/Resources/Python.app), or None."""
    for p in (Path(sys.base_prefix) / 'Resources' / 'Python.app', Path(sys.executable).resolve().parents[1] / 'Resources' / 'Python.app'):
        if p.is_dir(): return p
    return None


def ui_state():
    # Keep 'version' first-class: the Windows app tells a status from a failed request ({'error': ...}) by it, since a
    # status always has 'error' too (None, or the connection problem). Agent 0.8.6-0.8.8 got this wrong: stuck on Starting.
    c = load()
    return {'version': VERSION, 'paired': bool(c.get('token')), 'name': c.get('name'), 'server': c.get('server') or DEFAULT_SERVER,
            'status': STATE['status'], 'error': STATE['error'], 'paused': STATE['paused'], 'mode': c.get('mode', 'ask'),
            'notify': c.get('notify') is not False, 'session_min': int(c.get('session_min') or SESSION_MIN), 'folders': [str(r) for r in roots(c)],
            'service': service_installed(), 'as_service': AS_SERVICE, 'permissions': permissions() if c.get('remote_control') is True else {},
            'remote_control': c.get('remote_control') is True if MAC else None, 'python_app': '' if APP else str(python_app() or ''),
            'listed_as': listed_as(), 'busy': STATE.get('busy', False),
            'diagnosis': STATE.get('diagnosis'), 'proxy': c.get('proxy') or '', 'system_proxy': os.environ.get('PALVERSE_SYSTEM_PROXY', ''),  # a job is running: the Windows app does not update now
            **local_capabilities(c, 'desktop'), 'brain_login': STATE.get('brain_login', ''),
            'sessions': {k: int(v - time.time()) for k, v in SESSIONS.items() if v > time.time()}, 'log': list(STATE['log'])[:30]}


def pick_folder():
    if not MAC: raise NotImplementedError('type the folder in the terminal: palverse_agent.py folders add PATH')
    r = osa('POSIX path of (choose folder with prompt "A folder Palverse agents may read and write")')
    return r.stdout.strip() if r.returncode == 0 else None


def ui_action(o):
    a, c = o.get('action'), load()
    if a == 'pair':
        try: pair(str(o.get('code') or ''), o.get('name'), o.get('server') or None)
        except (urllib.error.URLError, OSError) as e:
            STATE['diagnosis'] = diagnose()
            raise ValueError('Palverse could not be reached: see Connection for why and how to fix it.') from e
        STATE['diagnosis'] = None; return 'Paired.'
    if a == 'diagnose':
        STATE['diagnosis'] = d = diagnose(c)
        n = len(d['issues'])
        return 'No problem found: Palverse is reachable.' if not n else f"Found {n} problem{'s' if n > 1 else ''}: see Connection."
    if a == 'proxy':
        from urllib.parse import urlsplit
        v = str(o.get('proxy') or '').strip()
        try: u = urlsplit(v)
        except ValueError: u = None
        if v and not (u and u.scheme in ('http', 'https') and u.hostname and u.port):
            raise ValueError('Enter the proxy as http://host:port (or http://user:password@host:port).')
        if v: c['proxy'] = v
        else: c.pop('proxy', None)
        save(c); STATE['diagnosis'] = diagnose(c)
        return ('Proxy saved. ' if v else 'Proxy cleared. ') + ('Palverse is reachable.' if not STATE['diagnosis']['issues'] else 'Still a problem: see Connection.')
    if a == 'trust_cert':
        # The person saw the issuer and fingerprint (the apps ask first): trust only if this computer is still shown that
        # exact certificate. agent.<host> (uploads) is trusted too when the same issuer signs its certificate.
        from urllib.parse import urlsplit
        want = str(o.get('sha256') or '').lower()
        host = urlsplit(c.get('server') or DEFAULT_SERVER).hostname or 'palverse.io'
        try: cert = presented_cert(c, host)
        except (OSError, ssl.SSLError, http.client.HTTPException) as e: raise ValueError(f'Could not read the certificate for {host} ({e}).') from e
        if not re.fullmatch(r'[0-9a-f]{64}', want) or cert['sha256'] != want:
            raise ValueError('The certificate changed since you saw it. Press Check again and look at the new one.')
        if "Let's Encrypt" in cert['issuer']:
            raise ValueError("This is Palverse's own certificate: set the date and time automatically instead.")
        pins = {host: cert}
        upload = urlsplit(STATE.get('upload') or '').hostname or 'agent.' + host
        try: other = presented_cert(c, upload)
        except (OSError, ssl.SSLError, http.client.HTTPException): other = None
        if other and other['issuer'] and other['issuer'] == cert['issuer']: pins[upload] = other
        c['trusted_certs'] = pins; save(c); STATE['diagnosis'] = diagnose(c)
        say('Trusted the certificate ' + ', '.join(f"{h} {v['sha256'][:16]}…" for h, v in pins.items()) + f" from {cert['issuer'] or 'an unknown issuer'}")
        return f"Trusted for {' and '.join(pins)}. " + ('Palverse is reachable.' if not [i for i in STATE['diagnosis']['issues'] if i['level'] == 'error']
                                                        else 'Still a problem: see Connection.')
    if a == 'cert_preview': return cert_preview(c)
    if a == 'untrust_cert':
        c.pop('trusted_certs', None); save(c); PINNED_IN_USE.clear(); STATE['diagnosis'] = diagnose(c)
        return 'That certificate is refused again.'
    if a == 'mode' and o.get('mode') in ('ask', 'auto'):
        c['mode'] = o['mode']
        SESSIONS.clear()
    elif a == 'notifications':  # show notifications of what agents do, or not (the Windows tray reads 'notify' from the state)
        c['notify'] = o.get('enabled') is True
    elif a == 'local_chrome':
        if not c.get('token'): raise ValueError('Pair this computer first.')
        if o.get('enabled') is True: chrome_driver()
        c['local_chrome'] = o.get('enabled') is True
    elif a == 'local_brain_add':
        if not c.get('token'): raise ValueError('Pair this computer first.')
        kind, name = o.get('type'), str(o.get('name') or '').strip()
        if kind not in LOCAL_BRAIN_TYPES or len(name) > 80:
            raise ValueError('Choose a provider and enter a name up to 80 characters.')
        name = name or ('Codex' if kind == 'codex' else 'Claude Code')
        local_binary(LOCAL_BRAIN_TYPES[kind])
        brains = c.setdefault('local_brains', [])
        if len(brains) >= 8: raise ValueError('This computer already has eight local Brains.')
        brains.append({'id': 'brain_' + _secrets.token_hex(16), 'type': kind, 'name': name})
    elif a == 'local_brain_login':
        instance = next((b for b in c.get('local_brains', []) if b['id'] == o.get('id')), None)
        if not c.get('token') or not instance: raise ValueError('Add this Brain first.')
        start_brain_login(instance)
        return 'Follow the provider sign-in instructions in Local execution.'
    elif a == 'local_brain_remove':
        c['local_brains'] = [b for b in c.get('local_brains', []) if b['id'] != o.get('id')]
    elif a == 'session': c['session_min'] = max(1, min(int(o.get('minutes') or 10), 480))
    elif a == 'add_folder':
        p = o.get('path') or pick_folder()
        if not p: return 'No folder chosen.'
        p = str(Path(p).expanduser().resolve())
        if Path(p) in (Path.home().resolve(), Path(Path(p).anchor)): raise ValueError('choose a specific folder, not your whole home folder or the disk')
        c['folders'] = list(dict.fromkeys([str(r) for r in roots(c)] + [p]))
    elif a == 'remove_folder':
        c['folders'] = [f for f in (str(r) for r in roots(c)) if f != o.get('path')] or [str(r) for r in roots(c)]
    elif a == 'pause':
        STATE['paused'] = True
        SESSIONS.clear()
        overlay('hide')
        return 'Paused: agents see this computer as offline.'
    elif a == 'resume': STATE['paused'] = False; STATE.pop('stopped_until', None); return 'Resumed.'
    elif a == 'stop':  # the Stop button on the "Palverse is working here" overlay
        SESSIONS.clear()
        STATE['stopped_until'] = time.time() + STOP_HOLD_S
        overlay('hide')
        say(f'  stopped on the computer: agents are refused for {STOP_HOLD_S} s, then must ask again')
        return 'Stopped. Agents must ask again before they use this computer.'
    elif a == 'stop_sessions':
        SESSIONS.clear()
        overlay('hide')
        return 'Every agent must ask again.'
    elif a == 'unpair':
        c.pop('token', None); c.pop('device', None); c.pop('remote_control', None); save(c)
        SESSIONS.clear()
        overlay('hide')
        return 'Forgotten on this computer. Remove it in Palverse too.'
    elif a == 'service_on':
        service_install()
        if not AS_SERVICE: threading.Timer(1.5, lambda: os._exit(0)).start()  # the service takes over from this window
        return 'Installed: it now starts at login and keeps running without a Terminal window.'
    elif a == 'service_off': service_remove(); return 'Removed from login items. Run it again with: python3 palverse_agent.py'
    elif a == 'remote_control' and MAC:
        enabled = o.get('enabled') is True
        if enabled and not c.get('token'): raise ValueError('Pair this Mac first.')
        if enabled == (c.get('remote_control') is True): return 'No change.'
        c['remote_control'] = enabled
        save(c)
        SESSIONS.clear()
        if not enabled:
            overlay('hide')
            return 'Remote Control is off.'
        request_permissions()
        return 'Remote Control is on. Review the permissions below.'
    elif a == 'ask_permissions' and MAC:
        if c.get('remote_control') is not True: raise ValueError(REMOTE_DISABLED)
        which = o.get('which')
        asked = request_permissions((which,) if which in ('accessibility', 'screen') else ('accessibility', 'screen'))
        return ('macOS asked for ' + ' and '.join(asked) + ': its list in System Settings now has this program; switch it on, then restart the agent.'
                if asked else 'Permission already allowed.')
    elif a == 'reveal_python':
        p = python_app()
        if not p: raise ValueError('Python.app not found: add the python3 program you run this with')
        subprocess.run(['open', '-R', str(p)]); return f'Shown in Finder: {p.name}. Drag it into the list in System Settings and switch it on.'
    elif a == 'permission' and o.get('which') in ('accessibility', 'screen'):
        if c.get('remote_control') is not True: raise ValueError(REMOTE_DISABLED)
        pane = 'Privacy_Accessibility' if o['which'] == 'accessibility' else 'Privacy_ScreenCapture'
        subprocess.run(['open', f'x-apple.systempreferences:com.apple.preference.security?{pane}']); return 'Opened System Settings.'
    else: raise ValueError('unknown action')
    save(c); return 'Saved.'


PAGE = '''<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Palverse Agent</title>
<style>body{font:14px -apple-system,system-ui;margin:0;background:#0f1522;color:#e8ecf4}main{max-width:720px;margin:auto;padding:24px}
h1{font-size:20px;margin:0 0 4px}.muted{color:#93a0b8}.box{background:#172033;border:1px solid #ffffff1a;border-radius:12px;padding:14px 16px;margin:14px 0}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.grow{flex:1}button,select,input{font:inherit;border-radius:8px;border:1px solid #ffffff2a;background:#ffffff12;color:inherit;padding:7px 12px}
button{cursor:pointer}button.ok{background:#3b6fe0;border-color:#3b6fe0}button.bad{background:#7a2232;border-color:#a33}input{background:#0b1220}
.tag{display:inline-block;padding:2px 9px;border-radius:9px;font-size:12px;border:1px solid #ffffff2a}.on{background:#14432a;border-color:#2e7d4f;color:#9be0b0}
.off{background:#5a3d14;border-color:#8a6a2a;color:#ffd79a}.err{background:#4a1f2a;border-color:#a33;color:#ffb3b3}h2{font-size:12px;letter-spacing:.6px;text-transform:uppercase;color:#7fb3ff;margin:0 0 8px}
table{width:100%;border-collapse:collapse}td{padding:5px 4px;border-top:1px solid #ffffff12;vertical-align:top}#note{min-height:18px;color:#9be0b0}</style>
<main><h1>Palverse Agent</h1><div class=muted id=sub></div><div id=note></div><div id=app></div></main>
<script>
const T=new URLSearchParams(location.search).get('t')||'';const $=s=>document.querySelector(s);const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function act(o){$('#note').textContent='…';try{const r=await fetch('/api/action',{method:'POST',headers:{'X-Token':T,'Content-Type':'application/json'},body:JSON.stringify(o)});const j=await r.json();$('#note').textContent=j.note||j.error||'';$('#note').style.color=r.ok?'#9be0b0':'#ffb3b3'}catch(e){$('#note').textContent='This window lost the agent (it may have moved to the service): reopen with python3 palverse_agent.py ui'}load()}
function diag(s){const d=s.diagnosis;if(!d||!d.issues.length)return '';
return `<div class=box style="border-color:#a33"><h2>Connection</h2>${d.issues.map(i=>`<p style="margin:6px 0"><span class="tag ${i.level==='warn'?'off':'err'}">${i.level==='warn'?'Warning':'Problem'}</span> <b>${esc(i.title)}</b><br><span class=muted>${esc(i.detail)}</span><br>How to fix: ${esc(i.fix)}${i.cert&&i.action==='trust_cert'?`<br><button data-trust="${esc(i.cert.sha256)}">Trust this certificate…</button>`:''}${i.action==='untrust_cert'?`<br><button data-untrust=1>Stop trusting it</button>`:''}</p>`).join('')}
<div class=row style="margin-top:8px"><input id=proxy class=grow placeholder="Proxy, if your network needs one: http://host:port" value="${esc(s.proxy)}"><button id=proxyb>Save proxy</button></div>
<div class=row style="margin-top:8px"><button class=ok data-a=diagnose>Check again</button>${d.issues.some(i=>i.it)?'<button id=itb>Copy message for IT</button>':''}<span class="muted grow">Checked ${ago(d.checked)}${d.proxy?' · proxy '+esc(d.proxy):''}</span></div></div>`}
function trustOk(c){return confirm(`Only on your company's network, after checking with IT.\n\nPalverse Agent will accept this exact certificate for ${c.host}, although this computer does not trust it. The network can then see what the agent sends and receives, screenshots and files included.\n\nIssued by: ${c.issuer||'unknown'}\nIssued to: ${c.subject||'unknown'}\nValid until: ${c.expires||'unknown'}\nSHA-256: ${c.sha256.match(/../g).join(':').toUpperCase()}\n\nAny other certificate is still refused. Trust it?`)}
async function pairNow(){const code=$('#code').value,name=$('#nm').value;if($('#trustc').checked){$('#note').textContent='Reading the certificate this network shows for Palverse…';let j;try{j=await (await fetch('/api/action',{method:'POST',headers:{'X-Token':T,'Content-Type':'application/json'},body:JSON.stringify({action:'cert_preview'})})).json()}catch(e){j={error:'The agent did not answer.'}}
if(j.error){$('#note').textContent=j.error;$('#note').style.color='#ffb3b3';return}if(j.cert){if(!trustOk(j.cert))return;await act({action:'trust_cert',sha256:j.cert.sha256})}}
act({action:'pair',code,name})}
function wireDiag(s){document.querySelectorAll('[data-trust]').forEach(b=>b.onclick=()=>{const c=s.diagnosis.issues.find(i=>i.cert&&i.cert.sha256===b.dataset.trust).cert;if(trustOk(c))act({action:'trust_cert',sha256:c.sha256})});
document.querySelectorAll('[data-untrust]').forEach(b=>b.onclick=()=>act({action:'untrust_cert'}));const b=$('#proxyb');if(b)b.onclick=()=>act({action:'proxy',proxy:$('#proxy').value});const it=$('#itb');if(it)it.onclick=()=>{navigator.clipboard.writeText(s.diagnosis.it_message+'\\n\\n'+s.diagnosis.issues.map(i=>i.title+': '+i.detail).join('\\n'));$('#note').textContent='Copied: send it to your IT team.'}}
function ago(t){const s=Math.round(Date.now()/1000-t);return s<60?s+' s ago':s<3600?Math.round(s/60)+' min ago':new Date(t*1000).toLocaleString()}
async function load(){let s;try{s=await (await fetch('/api/state',{headers:{'X-Token':T}})).json()}catch(e){return}
$('#sub').textContent=`version ${s.version} · ${s.server}`;
if(!s.paired){$('#app').innerHTML=diag(s)+`<div class=box><h2>Pair this computer</h2><p class=muted>In Palverse: Agent Settings → Capabilities → 💻 Computers → Add a computer, then enter the code.</p>
<div class=row><input id=code placeholder="CODE" style="width:130px;text-transform:uppercase"><input id=nm placeholder="Name (optional)" class=grow><button class=ok id=pairb>Pair</button></div><label class=muted style="display:block;margin-top:6px"><input type=checkbox id=trustc> My company inspects HTTPS traffic: trust its certificate (shows it first)</label>${s.error?`<p class="tag err">${esc(s.error)}</p>`:''}</div>`;
$('#pairb').onclick=pairNow;document.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>act({action:b.dataset.a}));wireDiag(s);return}
const st=s.paused?'<span class="tag off">Paused</span>':s.status==='online'?'<span class="tag on">Online</span>':`<span class="tag off">${esc(s.status)}</span>`;
const perm=(k,l)=>s.permissions[k]===undefined?'':`<div class=row><span class=grow>${l}</span>${s.permissions[k]?'<span class="tag on">Allowed</span>':`<span class="tag off">Not allowed</span><button data-perm="${k}">Open System Settings</button>`}</div>`;
const sess=Object.entries(s.sessions).map(([w,n])=>`${esc(w)} (${Math.ceil(n/60)} min left)`).join(', ');
$('#app').innerHTML=diag(s)+`<div class=box><div class=row><b class=grow>💻 ${esc(s.name)}</b>${st}${s.paused?'<button class=ok data-a=resume>Resume</button>':'<button data-a=pause>Pause</button>'}</div>${s.error?`<p class="tag err">${esc(s.error)}</p>`:''}</div>
<div class=box><h2>Asking you</h2><div class=row><label class=grow><input type=radio name=m value=ask ${s.mode==='ask'?'checked':''}> Ask before each action (dialog: Allow once / Allow ${s.session_min} min)</label></div>
<div class=row><label class=grow><input type=radio name=m value=auto ${s.mode==='auto'?'checked':''}> Allowed agents act without asking (a notification for each command, if they are on)</label></div>
<div class=row><label class=grow><input id=notif type=checkbox ${s.notify?'checked':''}> Show notifications of what agents do</label></div>
<div class=row style="margin-top:8px"><span class=grow>“Allow … min” lasts</span><select id=sm>${[5,10,15,30,60,120,240,480].map(n=>`<option ${n==s.session_min?'selected':''} value=${n}>${n} min</option>`).join('')}</select></div>
${sess?`<div class=row style="margin-top:8px"><span class=grow>Allowed now: ${sess}</span><button data-a=stop_sessions>Ask again</button></div>`:''}<p class=muted>Stop an agent at once: move the mouse to the top-left corner of the screen.</p></div>
<div class=box><h2>Local execution</h2>
<label><input id=local-chrome type=checkbox ${s.local_chrome?'checked':''}> Enable Remote Chrome on this computer</label>
<p class=muted>Install Chrome and a matching ChromeDriver. Chrome uses a dedicated profile for each workspace agent.</p>
<form id=brain-add class=row><select name=type aria-label="Brain provider"><option value=codex>Codex</option><option value=claude_code>Claude Code</option></select>
<input name=name maxlength=80 placeholder="Brain name" aria-label="Brain name" required><button>Add Brain</button></form>
<p class=muted>Brains added here are available to the paired workspace. Finish provider sign-in using the command next to the Brain.</p>
${s.local_brains.map(b=>`<div class=row><span class=grow>${esc(b.name)}<br><code>python3 palverse_agent.py brain-login ${esc(b.id)}</code></span><button data-brain-remove="${esc(b.id)}">Remove</button></div>`).join('')}</div>
<div class=box><h2>Folders agents may read and write</h2>${s.folders.map(f=>`<div class=row><code class=grow>${esc(f)}</code>${s.folders.length>1?`<button data-rm="${esc(f)}">Remove</button>`:''}</div>`).join('')}<div class=row style="margin-top:8px"><button data-a=add_folder>＋ Add a folder…</button></div></div>
${typeof s.remote_control==='boolean'?`<div class=box><h2>Remote Control</h2><p>Allow screen capture, mouse and keyboard control, and opening apps on this Mac.</p><button id=remoteControl>${s.remote_control?'Disable':'Enable'} Remote Control</button></div>`:''}
${s.remote_control && Object.keys(s.permissions).length?`<div class=box><h2>macOS permissions</h2>${perm('accessibility','Accessibility (mouse and keyboard)')}${perm('screen','Screen Recording (screenshots)')}<p class=muted>macOS lists it as <b>${esc(s.listed_as)}</b>: press “Ask macOS to add it”, then switch <b>${esc(s.listed_as)}</b> on in System Settings and restart the agent.
${s.listed_as==='Palverse Agent'?'':'Use <b>Palverse Agent.app</b> to see it listed as “Palverse Agent”.'}</p>
<div class=row style="margin-top:6px"><button class=ok data-a=ask_permissions>Ask macOS to add it</button>${s.python_app?`<button data-a=reveal_python>Show Python in Finder</button><code class=grow>${esc(s.python_app)}</code>`:''}</div></div>`:''}
<div class=box><h2>Start automatically</h2><div class=row><span class=grow>${s.service?'Runs as a login service: starts with your Mac, restarts if it stops, no Terminal window.':'Runs only while this program is open.'}</span>${s.service?'<button data-a=service_off>Turn off</button>':'<button class=ok data-a=service_on>Run as a service</button>'}</div></div>
<div class=box><h2>Recent actions</h2><table>${s.log.map(x=>`<tr><td class=muted style="white-space:nowrap">${ago(x.t)}</td><td>${esc(x.who)}</td><td class=grow>${esc(x.what)}${x.error?` <span class=muted>— ${esc(x.error)}</span>`:''}</td><td><span class="tag ${x.status==='done'?'on':x.status==='denied'?'off':'err'}">${esc(x.status)}</span></td></tr>`).join('')||'<tr><td class=muted>Nothing yet.</td></tr>'}</table></div>
<div class=box><div class=row><span class="grow muted">Forget the pairing on this computer (also remove it in Palverse).</span><button class=bad data-a=unpair>Unpair</button></div></div>`;
wireDiag(s);const remote=document.getElementById('remoteControl');if(remote)remote.onclick=()=>act({action:'remote_control',enabled:!s.remote_control});document.querySelectorAll('[data-a]').forEach(b=>b.onclick=()=>act({action:b.dataset.a}));document.querySelectorAll('[data-rm]').forEach(b=>b.onclick=()=>act({action:'remove_folder',path:b.dataset.rm}));
$('#local-chrome').onchange=e=>act({action:'local_chrome',enabled:e.target.checked});$('#notif').onchange=e=>act({action:'notifications',enabled:e.target.checked});
$('#brain-add').onsubmit=e=>{e.preventDefault();const f=new FormData(e.target);act({action:'local_brain_add',type:f.get('type'),name:f.get('name')})};
document.querySelectorAll('[data-brain-remove]').forEach(b=>b.onclick=()=>act({action:'local_brain_remove',id:b.dataset.brainRemove}));
document.querySelectorAll('[data-perm]').forEach(b=>b.onclick=()=>act({action:'permission',which:b.dataset.perm}));
document.querySelectorAll('[name=m]').forEach(r=>r.onchange=()=>act({action:'mode',mode:r.value}));$('#sm').onchange=e=>act({action:'session',minutes:+e.target.value})}
load();setInterval(()=>{if(!document.activeElement||!['INPUT','SELECT'].includes(document.activeElement.tagName))load()},3000);
</script>'''


class UI(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def ok(self):  # this computer only, and the secret token (a web page elsewhere cannot drive it)
        host = (self.headers.get('Host') or '').split(':')[0]
        t = self.headers.get('X-Token') or (parse_qs(urlparse(self.path).query).get('t') or [''])[0]
        return host in ('127.0.0.1', 'localhost') and _secrets.compare_digest(t, load().get('ui_token') or '-')

    def send(self, code, body, ctype='application/json'):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if not self.ok(): return self.send(403, {'error': 'open this page with: python3 palverse_agent.py ui'})
        p = urlparse(self.path).path
        if p == '/': return self.send(200, PAGE.encode(), 'text/html; charset=utf-8')
        if p == '/api/state': return self.send(200, ui_state())
        self.send(404, {'error': 'not found'})

    def do_POST(self):
        if not self.ok(): return self.send(403, {'error': 'forbidden'})
        try:
            o = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 20000)) or b'{}')
            r = ui_action(o); self.send(200, r if isinstance(r, dict) else {'note': r})
        except Exception as e: self.send(400, {'error': str(e)})


def ui_url(c=None):
    c = c or load()
    if not c.get('ui_token'): c['ui_token'] = _secrets.token_urlsafe(24); save(c)
    return f'http://127.0.0.1:{UI_PORT}/?t={c["ui_token"]}'


class _OwnPortServer(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows "reuse" would let two users' agents share the port


def serve_ui():
    ui_url()
    try: srv = (_OwnPortServer if WIN else ThreadingHTTPServer)(('127.0.0.1', UI_PORT), UI)
    except OSError as e:
        import errno
        if not WIN and e.errno != errno.EADDRINUSE: raise
        say(f'The settings page is off: port {UI_PORT} is in use ({e}).'); return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return True


# The config lock also protects older installations. This second lock spans
# separate profiles and OS accounts on the same computer.
_SERVER_LOCK = None
_SERVER = None
_OWNER = None


def server_key(c):
    from urllib.parse import urlsplit
    u = urlsplit(c.get('server') or DEFAULT_SERVER)
    host = (u.hostname or '').rstrip('.').lower().encode('idna').decode()
    if not host or u.scheme not in ('http', 'https'): raise ValueError('Invalid Palverse server')
    if ':' in host: host = '[' + host + ']'
    port = u.port
    suffix = '' if port is None or port == (443 if u.scheme == 'https' else 80) else ':' + str(port)
    return u.scheme + '://' + host + suffix + u.path.rstrip('/')


def instance_key(server):
    return hashlib.sha256(server.encode()).hexdigest()


def instance_dir():
    # A stop request is private to the OS account, even for portable profiles.
    root = Path(os.environ.get('LOCALAPPDATA', Path.home())) if WIN else Path.home()
    return root / '.palverse-agent' / 'instances'


def acquire_server(server):
    if WIN:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        create = kernel.CreateMutexW
        create.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        create.restype = ctypes.c_void_p
        handle = create(None, False, 'Global\\Palverse.Agent.' + instance_key(server))
        if not handle:
            if ctypes.get_last_error() == 5: return None  # another account
            raise ctypes.WinError(ctypes.get_last_error())
        if ctypes.get_last_error() == 183:
            kernel.CloseHandle(ctypes.c_void_p(handle))
            return None
        return handle
    if sys.platform.startswith('linux'):
        # systemd PrivateTmp isolates /tmp, but all users share the host network namespace.
        import errno
        guard = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            guard.bind('\0palverse-agent-' + instance_key(server))
            return guard
        except OSError as e:
            guard.close()
            if e.errno == errno.EADDRINUSE: return None
            raise
    import fcntl, stat
    path = Path('/tmp') / ('palverse-agent-' + instance_key(server) + '.lock')
    # Never write or unlink this shared inode. The OS releases the lock on exit.
    fd = os.open(path, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode): raise RuntimeError('Invalid Palverse lock file')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except BlockingIOError:
        os.close(fd)
        return None
    except BaseException:
        os.close(fd)
        raise


def release_server(handle):
    if WIN: ctypes.WinDLL('kernel32').CloseHandle(ctypes.c_void_p(handle))
    elif isinstance(handle, socket.socket): handle.close()
    else: os.close(handle)


def owner_file(server):
    return instance_dir() / (instance_key(server) + '.owner')


def read_owner(server):
    try:
        owner = owner_file(server).read_text().strip()
        return owner if re.fullmatch('[a-f0-9]{32}', owner) else ''
    except (OSError, UnicodeError): return ''


def monitor_takeover():
    while True:
        time.sleep(0.4)
        owner = _OWNER
        if not owner: continue
        stop = instance_dir() / (owner + '.stop')
        if stop.exists() and owner == _OWNER:
            stop.unlink(missing_ok=True)
            # Never signal a PID taken from disk. Only the matching worker exits.
            os._exit(73 if NATIVE else 0)


def claim_server(server):
    global _SERVER_LOCK, _SERVER, _OWNER
    if _SERVER == server: return True
    handle = acquire_server(server)
    if handle is None: return False
    old = _SERVER_LOCK
    try:
        path = owner_file(server)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        owner = _secrets.token_hex(16)
        tmp = path.with_suffix('.' + owner)
        tmp.write_text(owner)
        tmp.replace(path)
        _SERVER_LOCK, _SERVER, _OWNER = handle, server, owner
    except Exception:
        release_server(handle)
        raise
    if old is not None:
        release_server(old)
    else:
        threading.Thread(target=monitor_takeover, daemon=True).start()
    return True


def claim_worker():
    global _LOCK
    if not single(): return False
    claimed = False
    try:
        claimed = claim_server(server_key(load()))
        return claimed
    finally:
        if not claimed:
            _LOCK.close()
            _LOCK = None


def duplicate_info():
    server = server_key(load())
    data = {}
    if MAC and CONF.parent == Path.home() / 'Library' / 'Application Support' / 'Palverse Agent':
        try: data = mac_service_request(None)
        except Exception: pass
    # Legacy Mac login services predate the machine lock. Only offer to stop
    # the launchd job if it owns the authenticated connection and config lock.
    target = data.pop('_launch_agent', '')
    probe = acquire_server(server)
    if probe is None:
        target = read_owner(server)
    else:
        release_server(probe)
    if not data: data['error'] = 'Another agent is running for ' + server
    return {**data, 'duplicate': server, 'target': target}


def request_takeover(server, target):
    current = duplicate_info()
    if not target or (server, target) != (current['duplicate'], current['target']):
        raise RuntimeError('The running agent changed. Check its status again.')
    if target.startswith('launchd:'):
        subprocess.run(['launchctl', 'kill', 'SIGTERM', f'gui/{os.getuid()}/{LABEL}'],
                       check=True, capture_output=True, timeout=4)
    else:
        (instance_dir() / (target + '.stop')).touch(mode=0o600)
    for _ in range(60):
        time.sleep(0.1)
        if claim_worker(): return
    raise RuntimeError('The existing agent has not released its lock. No second worker was started.')


def wait_for_worker():
    """A second native app can show the existing service or explicitly take over."""
    channel = os.environ['PALVERSE_IPC_CHANNEL']
    for line in sys.stdin:
        req = json.loads(line)
        action = req.get('action')
        acquired = False
        try:
            if action is None:
                if claim_worker():
                    acquired = True
                    data = ui_state()
                else: data = duplicate_info()
            elif action.get('action') == 'takeover':
                request_takeover(action.get('server'), action.get('target'))
                acquired = True
                data = {'note': 'This app now runs the agent.'}
            elif MAC:
                data = mac_service_request(action)
            else: data = {'error': 'Another agent is running.'}
        except Exception as e: data = {'error': str(e)}
        print(channel + json.dumps({'id': req['id'], 'data': data}), flush=True)
        if acquired: return True
    return False


_LOCK = None
def single():
    """Only one copy runs at a time (a lock in the settings folder). False when another copy holds it."""
    global _LOCK
    CONF.parent.mkdir(parents=True, exist_ok=True)
    lock = open(CONF.parent / 'agent.lock', 'a+b')
    try:
        if WIN:
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return False
    _LOCK = lock
    return True


# ---------------------------------------------------------------- commands
COMMAND = os.environ.get('PALVERSE_COMMAND') or f'python3 {Path(sys.argv[0]).name}'  # how the person runs this (palverse-agent.cmd sets it)


def log_to(path):
    """Send the output to a file (a background copy has no window). One older file is kept past 5 MB."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.stat().st_size > 5 * 1024 * 1024: path.replace(path.with_name(path.name + '.old'))
    except OSError: pass
    sys.stdout = sys.stderr = open(path, 'a', encoding='utf-8', errors='replace', buffering=1)


def cmd_pair(a):
    try: c = pair(a.code, a.name, a.server)
    except ValueError as e: sys.exit(f'Pairing failed: {e}')
    print(f"Paired as “{c['name']}”. Allowed folder: {c['folders'][0]}. Now run:  {COMMAND}")


def cmd_run(a):
    if getattr(a, 'log', None): log_to(a.log)
    service = ('remote-chrome' if getattr(a, 'remote_chrome', False) else
               'headless' if getattr(a, 'headless', False) else 'desktop')
    headless = service != 'desktop'
    if service == 'remote-chrome' and not sys.platform.startswith('linux'):
        sys.exit('The Remote Chrome service requires Linux.')
    if NATIVE: follow_parent()
    if not claim_worker():
        if NATIVE:
            if not wait_for_worker(): return
        elif AS_SERVICE and not getattr(a, 'take_over', False):
            say('Another agent is running for ' + server_key(load()) + '. Waiting for it to stop.')
            while not claim_worker(): time.sleep(15)
        else:
            info = duplicate_info()
            print('Another agent is running on this computer for ' + info['duplicate'] + '.', file=sys.stderr)
            if not info['target']:
                sys.exit('Stop the existing agent from its original account or app first.')
            approved = getattr(a, 'take_over', False)
            if not approved and sys.stdin and sys.stdin.isatty():
                approved = input('Stop that agent and take over? Active work may be interrupted. [y/N] ').strip().lower() in ('y', 'yes')
            if not approved: sys.exit('Keeping the existing agent. Use run --take-over to replace it.')
            try: request_takeover(info['duplicate'], info['target'])
            except Exception as e: sys.exit(str(e))
    if headless:
        say(f'Palverse agent {VERSION} running {service}')
        try: worker(service=service)
        except KeyboardInterrupt: say('Stopped.')
        return

    if WIN: win_init()
    if NATIVE:
        threading.Thread(target=native_requests, daemon=True).start()
    else:
        ui_ready = serve_ui()
    c = load()
    say(f"Palverse desktop agent {VERSION}: “{c.get('name') or 'not paired'}” · mode {c.get('mode', 'ask')} · Ctrl+C to stop")
    if MAC and not NATIVE and ui_ready and not getattr(a, 'no_open', False) and not AS_SERVICE and not c.get('token'): subprocess.run(['open', ui_url()])
    try: worker()
    except KeyboardInterrupt: print('\nStopped. Agents now see this computer as offline.')
    finally:
        for profile in list(LOCAL_BROWSERS):
            close_local_browser(profile)


def cmd_ui(a):
    url = ui_url()
    def open_ui():
        if MAC: subprocess.Popen(['open', url])
        elif WIN: os.startfile(url)
        else: print(url)
    if single():
        print('The agent is not running: starting it (Ctrl+C stops it).')
        _LOCK.close()
        a.no_open = True
        open_ui()
        return cmd_run(a)
    open_ui()


def cmd_doctor(a):
    d = diagnose(); print(diagnosis_text(d))
    if any(i['it'] for i in d['issues']): print('\nMessage for IT: ' + IT_MESSAGE)
    raise SystemExit(1 if d['issues'] else 0)


def cmd_status(a):
    c = load()
    if not c.get('token'): print('Not paired.'); return
    code, d = call(c, 'POST', '/api/device/hello', {'version': VERSION, 'mode': c.get('mode', 'ask')}, timeout=20)
    print(json.dumps({'name': c.get('name'), 'server': c.get('server'), 'mode': c.get('mode', 'ask'), 'folders': [str(r) for r in roots(c)],
                      'palverse': d.get('device') if code == 200 else f'error {code}: {d.get("error")}'}, indent=1))


def cmd_mode(a):
    c = load(); c['mode'] = a.mode; save(c)
    print('Every action now needs your Allow.' if a.mode == 'ask' else 'Allowed agents now act without asking (you still get a notification). Use "mode ask" to go back.')


def cmd_proxy(a):
    if a.url:
        try: print(ui_action({'action': 'proxy', 'proxy': '' if a.url == 'off' else a.url}))
        except ValueError as e: sys.exit(str(e))
    else: print(load().get('proxy') or 'No proxy set (the system setting is used).')


def cmd_folders(a):
    c = load(); fs = c.get('folders') or [str(Path.home() / 'Palverse')]
    if a.op == 'add' and a.path:
        p = str(Path(a.path).expanduser().resolve())
        if Path(p) in (Path.home().resolve(), Path(Path(p).anchor)): sys.exit('Choose a specific folder, not your whole home folder or the disk.')
        fs = list(dict.fromkeys(fs + [p]))
    elif a.op == 'remove' and a.path:
        fs = [f for f in fs if f != str(Path(a.path).expanduser().resolve())] or fs
    c['folders'] = fs; save(c); print('\n'.join(fs))


def cmd_session(a):
    c = load(); c['session_min'] = max(1, min(int(a.minutes), 480)); save(c)
    print(f"“Allow {c['session_min']} min” in the dialog now lets an agent act for {c['session_min']} minutes without asking. Restart the agent to apply it.")


def cmd_unpair(a):
    c = load(); c.pop('token', None); c.pop('device', None); c.pop('remote_control', None); save(c); print('Forgotten on this computer. Remove it in Palverse too (Agent Settings → Computers).')


def cmd_service(a):
    """Start at login without a window (a macOS LaunchAgent that launchd restarts if it stops): service on | off | status."""
    if not MAC: sys.exit('The login service is for macOS. On Linux, use the systemd unit in INSTALL-SOP.md.')
    if a.op == 'on':
        if not load().get('token'): sys.exit('Pair first: python3 palverse_agent.py pair CODE')
        service_install()
        print(f'Installed: Palverse Agent now starts at login and restarts if it stops. Log: ~/Library/Logs/Palverse Agent.log\n'
              f'It runs {Path(__file__).resolve()}: keep the file there, or run "service on" again after moving it.\n'
              'Stop any copy running in a Terminal window (Ctrl+C): only one copy runs at a time.')
    elif a.op == 'off':
        service_remove(); print('Removed: it no longer starts at login.')
    else:
        r = subprocess.run(['launchctl', 'print', f'gui/{os.getuid()}/{LABEL}'], capture_output=True, text=True)
        state = next((l.split('=', 1)[1].strip() for l in r.stdout.splitlines() if l.strip().startswith('state =')), None)
        print(f'Installed, {state}' if service_installed() and state else 'Installed, not loaded' if service_installed() else 'Not installed')


def brain_login_command(instance):
    binary = local_binary(LOCAL_BRAIN_TYPES[instance['type']])
    args = ['auth', 'login'] if instance['type'] == 'claude_code' else ['login', '--device-auth']
    return [binary, *args]


def start_brain_login(instance):
    if STATE.get('brain_login_running'):
        raise RuntimeError('A provider sign-in is already running.')
    args, env = brain_login_command(instance), local_brain_env(instance)
    STATE.update(brain_login_running=True, brain_login='Waiting for provider sign-in instructions…')
    def run():
        try:
            with subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, errors='replace') as child:
                timer = threading.Timer(600, child.kill)
                timer.start()
                try:
                    output = ''
                    for line in child.stdout:
                        output = (output + re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', line))[-2500:]
                        STATE['brain_login'] = output.strip()
                    if child.wait() == 0:
                        STATE['brain_login'] = 'Provider sign-in complete.'
                    elif not output.strip():
                        STATE['brain_login'] = 'Provider sign-in failed.'
                finally:
                    timer.cancel()
        except OSError:
            STATE['brain_login'] = 'Could not start provider sign-in.'
        finally:
            STATE['brain_login_running'] = False
    threading.Thread(target=run, daemon=True).start()


def mac_service_request(action):
    """Use the existing login service only when it owns both the lock and our connected socket."""
    token = load().get('ui_token')
    if not token:
        raise RuntimeError('Another Palverse Agent is running. Quit the other app to use this one.')
    conn = http.client.HTTPConnection('127.0.0.1', UI_PORT, timeout=4 if action is None else 40)
    try:
        conn.connect()
        # Check the accepted connection before sending the UI token. A listener on the
        # usual port alone is not proof that this is the process holding agent.lock.
        def files(*args):
            return subprocess.check_output(['/usr/sbin/lsof', '-nP', '-a', '-u', str(os.getuid()),
                                            '-Fpn', *args], text=True, timeout=2, stderr=subprocess.DEVNULL).splitlines()
        holders = {line for line in files(str(CONF.parent / 'agent.lock')) if line.startswith('p')}
        peer = f'n127.0.0.1:{UI_PORT}->127.0.0.1:{conn.sock.getsockname()[1]}'
        pid = None
        for line in files(f'-iTCP:{UI_PORT}'):
            if line.startswith('p'): pid = line
            if line == peer and pid in holders: break
        else:
            raise RuntimeError('Could not verify the running Palverse service.')
        headers = {'X-Token': token, 'Content-Type': 'application/json'}
        if action is None:
            conn.request('GET', '/api/state', headers=headers)
        else:
            conn.request('POST', '/api/action', json.dumps(action), headers)
        response = conn.getresponse()
        data = json.load(response)
        if response.status == 403:
            raise RuntimeError('The running service rejected the settings request.')
        if action is None and 'version' in data:
            data['login_service'] = True
            job = subprocess.run(['launchctl', 'print', f'gui/{os.getuid()}/{LABEL}'],
                                 capture_output=True, text=True, timeout=2)
            if (job.returncode == 0 and server_key(data) == server_key(load())
                    and re.search(r'(?m)^\s*pid = ' + pid[1:] + r'$', job.stdout)):
                data['_launch_agent'] = 'launchd:' + pid[1:]
        return data
    except (OSError, subprocess.SubprocessError, http.client.HTTPException) as e:
        raise RuntimeError('Cannot reach the running Palverse service. Check for another open copy.') from e
    finally:
        conn.close()


def native_requests():
    """Settings requests use the native parent's inherited pipes."""
    channel = os.environ['PALVERSE_IPC_CHANNEL']
    def respond(request):
        try:
            if request['action'] is None:
                data = ui_state()
            else:
                result = ui_action(request['action'])
                data = result if isinstance(result, dict) else {'note': result}
        except Exception as e:
            data = {'error': str(e)}
        print(channel + json.dumps({'id': request['id'], 'data': data}), flush=True)

    for line in sys.stdin:
        try:
            request = json.loads(line)
            if not isinstance(request['id'], str) or not (request['action'] is None or isinstance(request['action'], dict)):
                continue
        except (ValueError, TypeError, KeyError):
            continue
        threading.Thread(target=respond, args=(request,), daemon=True).start()


def cmd_brain_login(a):
    c = load()
    instance = next((b for b in c.get('local_brains', []) if b['id'] == a.id), None)
    if not c.get('token') or not instance:
        sys.exit('Add this Brain in the paired Palverse Agent first.')
    sys.exit(subprocess.call(brain_login_command(instance), env=local_brain_env(instance)))


def main():
    ap = argparse.ArgumentParser(prog='palverse_agent.py', description='Palverse desktop agent'); sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('pair'); p.add_argument('code'); p.add_argument('--name'); p.add_argument('--server')
    p = sub.add_parser('run')
    p.add_argument('--take-over', action='store_true', help='stop the existing same-account worker for this server before starting')
    p.add_argument('--no-open', action='store_true')
    p.add_argument('--log', metavar='FILE', nargs='?', const=str(Path(__file__).with_name('agent.log')),
                   help='write the output to FILE (default: agent.log next to this program)')
    services = p.add_mutually_exclusive_group()
    services.add_argument('--headless', action='store_true', help='run without a local UI and accept only command and file jobs')
    services.add_argument('--remote-chrome', action='store_true', help='run the Linux Remote Chrome service')
    sub.add_parser('ui')
    sub.add_parser('brain-login').add_argument('id')
    sub.add_parser('status'); sub.add_parser('unpair'); sub.add_parser('version')
    sub.add_parser('doctor', help='check why this computer cannot reach Palverse, and what fixes it')
    sub.add_parser('mode').add_argument('mode', choices=('ask', 'auto'))
    sub.add_parser('proxy').add_argument('url', nargs='?', help='http://host:port, or off')
    sub.add_parser('session').add_argument('minutes', type=int)
    sub.add_parser('service', help='macOS: start at login and restart if it stops').add_argument('op', nargs='?', choices=('on', 'off', 'status'), default='status')
    p = sub.add_parser('folders'); p.add_argument('op', nargs='?', choices=('add', 'remove')); p.add_argument('path', nargs='?')
    a = ap.parse_args()
    if a.cmd == 'version': print(VERSION); return
    {'pair': cmd_pair, 'status': cmd_status, 'mode': cmd_mode, 'folders': cmd_folders, 'unpair': cmd_unpair, 'session': cmd_session, 'proxy': cmd_proxy,
     'ui': cmd_ui, 'service': cmd_service, 'brain-login': cmd_brain_login, 'doctor': cmd_doctor}.get(a.cmd, cmd_run)(a)


if __name__ == '__main__':
    main()
