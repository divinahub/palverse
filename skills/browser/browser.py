#!/usr/bin/env python3
"""Palverse skill: a web browser of the agent's own (headless Chromium through Playwright, on the agent host of the self-hosted
bundle). Open pages, read them, click, fill in forms, take screenshots, run JavaScript; several steps in one go with `steps`.
Each agent has its own browser profile next to its workspace (cookies and sign-ins are kept between turns). Addresses on this
install's private network (the API, the database, other containers, this machine) are refused: only the public internet.

  python3 browser.py open <url> [--max-chars N]       load a page: URL, title and its text
  python3 browser.py text [--max-chars N]             the current page's text
  python3 browser.py links [--max N]                  the current page's links (text and address)
  python3 browser.py shot [-o file.png] [--full]      a screenshot of the current page, saved in your workspace
  python3 browser.py click <target>                   click (a CSS selector, or text=Some text)
  python3 browser.py fill <selector> <value>          type into a field
  python3 browser.py press <key>                      press a key (Enter, Tab, ArrowDown…)
  python3 browser.py js "<script>"                    run JavaScript in the page; the script returns a value (printed as JSON)
  python3 browser.py steps '<json list>'              several steps in one browser session (forms, sign-ins)"""
import argparse, ipaddress, json, os, socket, sys, time
from pathlib import Path
from urllib.parse import urlparse

for _pw in ('/opt/ms-playwright', '/ms-playwright'):  # where the agent image installs Chromium: an agent's turn may not carry the variable
    if not os.environ.get('PLAYWRIGHT_BROWSERS_PATH') and os.path.isdir(_pw): os.environ['PLAYWRIGHT_BROWSERS_PATH'] = _pw


def _profile():  # next to the agent's workspace; a folder it cannot write (a turn started elsewhere): inside the workspace instead
    if os.environ.get('PALVERSE_BROWSER_PROFILE'): return Path(os.environ['PALVERSE_BROWSER_PROFILE'])
    up = Path.cwd().parent
    return up / 'browser-profile' if os.access(up, os.W_OK) else Path.cwd() / '.browser-profile'


PROFILE = _profile()
LAST = PROFILE / 'last-page.json'  # the page each command starts from (commands are separate runs)
WAIT_MS, TEXT_MAX = 30000, 20000
_ok = {}


def fail(msg):
    print(msg, file=sys.stderr); sys.exit(1)


def public(host):
    """True when every address of the host is on the public internet (never this install's network or this machine)."""
    if host in _ok: return _ok[host]
    try: addrs = {a[4][0] for a in socket.getaddrinfo(host, None)}
    except OSError: addrs = set()
    good = bool(addrs) and all(ipaddress.ip_address(a.split('%')[0]).is_global for a in addrs)
    _ok[host] = good
    return good


def checked(url):
    u = urlparse(url or '')
    if u.scheme not in ('http', 'https') or not u.hostname: fail(f'Open an http or https address (not "{url}").')
    if not public(u.hostname): fail(f'{u.hostname} is not on the public internet: the browser only opens public websites.')
    return url


def guard(route):
    u = urlparse(route.request.url)
    if u.scheme in ('data', 'blob', 'about'): return route.continue_()
    if u.scheme not in ('http', 'https', 'ws', 'wss') or not u.hostname or not public(u.hostname): return route.abort()
    return route.continue_()


def start(p):
    PROFILE.mkdir(parents=True, exist_ok=True)
    ctx = p.chromium.launch_persistent_context(str(PROFILE / 'chromium'), headless=True, viewport={'width': 1280, 'height': 800}, locale='en-US',
                                               args=['--no-sandbox', '--disable-dev-shm-usage'])  # the container is the sandbox; small /dev/shm
    ctx.route('**/*', guard)  # also redirects and the page's own requests
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.set_default_timeout(WAIT_MS)
    return ctx, page


def remembered():
    try: return json.loads(LAST.read_text()).get('url')
    except (OSError, ValueError): return None


def remember(page):
    if page.url.startswith('http'): LAST.write_text(json.dumps({'url': page.url, 'at': time.time()}))


def settle(page):
    try: page.wait_for_load_state('networkidle', timeout=8000)
    except Exception: pass


def goto(page, url):
    page.goto(checked(url), wait_until='domcontentloaded'); settle(page)


def resume(page):
    url = remembered()
    if not url: fail('No page is open yet. Start with: open <url>')
    goto(page, url)


def text_of(page, n):
    t = page.evaluate("() => document.body ? document.body.innerText : ''") or ''
    t = '\n'.join(l.strip() for l in t.splitlines() if l.strip())
    return t[:n] + (f'\n[… {len(t) - n:,} more characters: use --max-chars]' if len(t) > n else '')


def head(page): return f'URL: {page.url}\nTitle: {page.title()}'


def shot_name(name):
    name = name or f'screenshot-{time.strftime("%Y%m%d-%H%M%S")}.png'
    if '/' in name or name.startswith('.') or not name.lower().endswith('.png'): fail('Give the screenshot a plain file name ending in .png (it is saved in your workspace).')
    return name


def target(page, t):
    return page.get_by_text(t[5:], exact=False).first if t.startswith('text=') else page.locator(t).first


def links(page, n):
    rows = page.evaluate("""() => [...document.querySelectorAll('a[href]')].map(a => [a.innerText.trim().replace(/\\s+/g, ' ').slice(0, 120), a.href])
                                 .filter(([t, h]) => h.startsWith('http'))""")
    seen, out = set(), []
    for t, h in rows:
        if h in seen: continue
        seen.add(h); out.append(f'- {t or "(no text)"} → {h}')
        if len(out) >= n: break
    return '\n'.join(out) or 'No links on this page.'


def step(page, s, out):
    """One step of `steps`: {"open": url} {"click": target} {"fill": [selector, value]} {"press": key} {"wait": seconds}
    {"text": max_chars} {"shot": "file.png"} {"js": "script"} {"links": max}"""
    if not isinstance(s, dict) or len(s) != 1: fail(f'Each step is one key, like {{"click": "text=Sign in"}} (got {s!r}).')
    (k, v), = s.items()
    if k == 'open': goto(page, v); out.append(head(page))
    elif k == 'click': target(page, str(v)).click(); settle(page); out.append(f'Clicked {v} → {page.url}')
    elif k == 'fill':
        if not (isinstance(v, list) and len(v) == 2): fail('fill takes [selector, value].')
        target(page, str(v[0])).fill(str(v[1])); out.append(f'Filled {v[0]}')
    elif k == 'press': page.keyboard.press(str(v)); settle(page); out.append(f'Pressed {v} → {page.url}')
    elif k == 'wait': page.wait_for_timeout(min(30, float(v)) * 1000); out.append(f'Waited {v}s')
    elif k == 'text': out.append(head(page) + '\n\n' + text_of(page, int(v) if isinstance(v, int) and v > 0 else TEXT_MAX))
    elif k == 'shot': n = shot_name(v if isinstance(v, str) else None); page.screenshot(path=n); out.append(f'Saved {n}')
    elif k == 'js': out.append(json.dumps(page.evaluate(f'() => {{ {v} }}'), ensure_ascii=False, default=str)[:TEXT_MAX])
    elif k == 'links': out.append(links(page, int(v) if isinstance(v, int) else 50))
    else: fail(f'Unknown step "{k}".')


def main(argv):
    ap = argparse.ArgumentParser(prog='browser.py', description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    o = sub.add_parser('open'); o.add_argument('url'); o.add_argument('--max-chars', type=int, default=4000)
    t = sub.add_parser('text'); t.add_argument('--max-chars', type=int, default=TEXT_MAX)
    lk = sub.add_parser('links'); lk.add_argument('--max', type=int, default=50)
    sh = sub.add_parser('shot'); sh.add_argument('-o', dest='out'); sh.add_argument('--full', action='store_true')
    c = sub.add_parser('click'); c.add_argument('target')
    f = sub.add_parser('fill'); f.add_argument('selector'); f.add_argument('value')
    pr = sub.add_parser('press'); pr.add_argument('key')
    j = sub.add_parser('js'); j.add_argument('script')
    st = sub.add_parser('steps'); st.add_argument('json')
    a = ap.parse_args(argv)
    if a.cmd == 'open': checked(a.url)
    try: from playwright.sync_api import sync_playwright
    except ImportError: fail('The browser is not installed on this agent host.')
    with sync_playwright() as p:
        ctx, page = start(p)
        try:
            if a.cmd == 'open': goto(page, a.url); print(head(page) + '\n\n' + text_of(page, a.max_chars))
            elif a.cmd == 'steps':
                try: steps = json.loads(a.json)
                except ValueError: fail('steps takes a JSON list, like \'[{"open": "https://example.com"}, {"text": 3000}]\'.')
                if not isinstance(steps, list) or not steps: fail('steps takes a non-empty JSON list.')
                if not (isinstance(steps[0], dict) and 'open' in steps[0]): resume(page)
                out = []
                for s in steps[:40]: step(page, s, out)
                print('\n\n'.join(out))
            else:
                resume(page)
                if a.cmd == 'text': print(head(page) + '\n\n' + text_of(page, a.max_chars))
                elif a.cmd == 'links': print(head(page) + '\n\n' + links(page, a.max))
                elif a.cmd == 'shot': n = shot_name(a.out); page.screenshot(path=n, full_page=a.full); print(f'Saved {n} ({page.url})')
                elif a.cmd == 'click': target(page, a.target).click(); settle(page); print(f'Clicked → {head(page)}')
                elif a.cmd == 'fill': target(page, a.selector).fill(a.value); print(f'Filled {a.selector}. A fill is kept only within one run: use steps to fill and submit together.')
                elif a.cmd == 'press': page.keyboard.press(a.key); settle(page); print(f'Pressed {a.key} → {head(page)}')
                elif a.cmd == 'js': print(json.dumps(page.evaluate(f'() => {{ {a.script} }}'), ensure_ascii=False, default=str)[:TEXT_MAX])
            remember(page)
        except SystemExit: raise
        except Exception as e: fail(f'The browser could not do that: {str(e).splitlines()[0][:300] if str(e) else type(e).__name__}')
        finally: ctx.close()


if __name__ == '__main__':
    main(sys.argv[1:])
