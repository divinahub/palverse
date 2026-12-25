#!/usr/bin/env python3
"""The workspace's Palverse Issues for an agent (docs/agent-issues.md). Standard library only.

Authenticates with PALVERSE_TOKEN_ISSUES (a short-lived token Palverse mints for each turn) against PALVERSE_API.

  issue.py agents
  issue.py list [--status S] [--assignee AGENT] [--raised-by AGENT] [--type bug|feature]
  issue.py mine
  issue.py show ID
  issue.py create "TITLE" [--description TEXT | --description-file PATH] [--type T] [--priority P] [--assignee AGENT] [--image PATH]… [--file PATH]…
  issue.py edit ID [--title T] [--description D | --description-file PATH] [--type T] [--priority P] [--image PATH]… [--file PATH]… [--remove ATTACHMENT_ID]…
  issue.py comment ID ["TEXT"] [--image PATH]… [--file PATH]…
  issue.py download ID ATTACHMENT_ID [--out PATH]      save one of the issue's images or files (ids: issue.py show)
  issue.py assign ID AGENT [--note TEXT]
  issue.py status ID STATUS [--note TEXT] [--needs-approval QUESTION]
"""
import argparse, base64, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

TIMEOUT = 60


def fail(msg, code=1):
    print(msg, file=sys.stderr); sys.exit(code)


IMG_EXT, FILE_EXT, MAX_IMG, MAX_FILE, MAX_EACH = ('.png', '.jpg', '.jpeg', '.webp', '.gif'), ('.txt', '.md'), 10 * 1024 * 1024, 200 * 1024, 3


def attachments(paths, exts, limit, what):
    """[{name, data(base64)}] from files in the workspace; Palverse re-encodes images (WebP, up to 1280 px)."""
    if len(paths or []) > MAX_EACH: fail(f'Attach at most {MAX_EACH} {what}s at a time (add more with another edit or comment).')
    out = []
    for p in paths or []:
        f = Path(p)
        if f.suffix.lower() not in exts: fail(f'{p}: a{"n" if what == "image" else ""} {what} must be ' + ', '.join(exts))
        try: raw = f.read_bytes()
        except OSError as e: fail(f'{p}: {e.strerror or e}')
        if len(raw) > limit: fail(f'{p}: larger than {limit // 1024 // 1024 or limit // 1024}{"MB" if limit >= 1024 * 1024 else "KB"}')
        out.append({'name': f.name, 'data': base64.b64encode(raw).decode()})
    return out


def with_files(o, b):
    ims, fls = attachments(o.image, IMG_EXT, MAX_IMG, 'image'), attachments(o.file, FILE_EXT, MAX_FILE, 'text file')
    return {**b, **({'images': ims} if ims else {}), **({'files': fls} if fls else {})}


def raw_get(path):
    base, token = os.environ.get('PALVERSE_API', '').rstrip('/'), os.environ.get('PALVERSE_TOKEN_ISSUES', '')
    if not base or not token: fail('Issues are not available in this session (Palverse did not grant an issues token). Tell the person.')
    req = urllib.request.Request(base + '/api/agent/issues' + path, headers={'Authorization': 'Bearer ' + token, 'User-Agent': 'palverse-skill-issues/1'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r: return r.read(), r.headers.get('content-type', '')
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b'{}')
        except ValueError: d = {}
        fail(f'Error: {d.get("error") or f"HTTP {e.code}"}', 2)
    except (urllib.error.URLError, TimeoutError) as e:
        fail(f'Error: Palverse is unreachable ({getattr(e, "reason", e)}). Try again in a minute.', 3)


def api(method, path='', body=None):
    base, token = os.environ.get('PALVERSE_API', '').rstrip('/'), os.environ.get('PALVERSE_TOKEN_ISSUES', '')
    if not base or not token: fail('Issues are not available in this session (Palverse did not grant an issues token). Tell the person.')
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + '/api/agent/issues' + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'User-Agent': 'palverse-skill-issues/1'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b'{}')
        except ValueError: d = {}
        err = d.get('error') or f'HTTP {e.code}'
        if e.code == 401: err = 'the issues token expired or is invalid; ask the person to send the request again'
        fail(f'Error: {err}', 2)
    except (urllib.error.URLError, TimeoutError) as e:
        fail(f'Error: Palverse is unreachable ({getattr(e, "reason", e)}). Try again in a minute.', 3)


def out(o): print(json.dumps(o, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(prog='issue.py'); sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('agents'); sub.add_parser('mine')
    ls = sub.add_parser('list')
    for f in ('--status', '--assignee', '--raised-by', '--type'): ls.add_argument(f)
    sub.add_parser('show').add_argument('id', type=int)
    c = sub.add_parser('create'); c.add_argument('title')
    e = sub.add_parser('edit'); e.add_argument('id', type=int); e.add_argument('--title')
    for p in (c, e):
        p.add_argument('--description'); p.add_argument('--description-file'); p.add_argument('--type', choices=['bug', 'feature'])
        p.add_argument('--priority', choices=['low', 'med', 'high'])
    c.add_argument('--assignee')
    m = sub.add_parser('comment'); m.add_argument('id', type=int); m.add_argument('text', nargs='?', default='')
    for p in (c, e, m): p.add_argument('--image', action='append', metavar='PATH'); p.add_argument('--file', action='append', metavar='PATH')
    e.add_argument('--remove', action='append', metavar='ATTACHMENT_ID')
    dl = sub.add_parser('download'); dl.add_argument('id', type=int); dl.add_argument('attachment'); dl.add_argument('--out')
    a = sub.add_parser('assign'); a.add_argument('id', type=int); a.add_argument('agent'); a.add_argument('--note')
    s = sub.add_parser('status'); s.add_argument('id', type=int); s.add_argument('status'); s.add_argument('--note'); s.add_argument('--needs-approval', metavar='QUESTION')
    o = ap.parse_args()
    if o.cmd == 'agents': return out(api('GET', '/agents'))
    if o.cmd == 'mine': return out(api('GET', '?' + urllib.parse.urlencode({'assignee': 'me', 'status': 'active'})))
    if o.cmd == 'list':
        q = {k: v for k, v in (('status', o.status), ('assignee', o.assignee), ('raised_by', o.raised_by), ('type', o.type)) if v}
        return out(api('GET', ('?' + urllib.parse.urlencode(q)) if q else ''))
    if o.cmd == 'show': return out(api('GET', f'/{o.id}'))
    if o.cmd in ('create', 'edit'):
        desc = Path(o.description_file).read_text(encoding='utf-8') if o.description_file else o.description
        b = {k: v for k, v in (('title', o.title), ('description', desc), ('type', o.type), ('priority', o.priority),
                               ('assignee', getattr(o, 'assignee', None))) if v is not None}
        b = with_files(o, b)
        if o.cmd == 'create': return out(api('POST', '', b))
        if o.remove: b['remove'] = o.remove
        if not b: fail('Say what to change: --title, --description, --type, --priority, --image, --file or --remove.')
        return out(api('PUT', f'/{o.id}', b))
    if o.cmd == 'comment':
        b = with_files(o, {'comment': o.text})
        if not o.text and len(b) == 1: fail('Write the comment, or attach --image / --file.')
        return out(api('POST', f'/{o.id}/comment', b))
    if o.cmd == 'download':
        data, ct = raw_get(f'/{o.id}/attachments/{urllib.parse.quote(o.attachment, safe="")}')
        dest = Path(o.out or f'issue-{o.id}-{o.attachment[:8]}' + ('.webp' if 'image' in ct else '.txt'))
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data)
        return out({'saved': str(dest), 'bytes': len(data), 'type': ct.split(';')[0]})
    if o.cmd == 'assign': return out(api('POST', f'/{o.id}/assign', {'assignee': o.agent, **({'note': o.note} if o.note else {})}))
    if o.needs_approval and o.status != 'done': fail('--needs-approval goes with done: status ID done --note "…" --needs-approval "<question>".')
    return out(api('POST', f'/{o.id}/status', {'status': o.status, **({'note': o.note} if o.note else {}), **({'approval': o.needs_approval} if o.needs_approval else {})}))


if __name__ == '__main__':
    main()
