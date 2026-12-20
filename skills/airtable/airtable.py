#!/usr/bin/env python3
"""Airtable for a Palverse agent, through the Palverse API (api-py/data_tools.py). Standard library only.
Palverse holds the workspace's Airtable token; this script authenticates with PALVERSE_TOKEN_AIRTABLE (one turn only)."""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path


def fail(msg, code=1):
    print(msg, file=sys.stderr); sys.exit(code)


def api(method, path, body=None, query=None):
    base, token = os.environ.get('PALVERSE_API', '').rstrip('/'), os.environ.get('PALVERSE_TOKEN_AIRTABLE', '')
    if not base or not token: fail('Airtable is not available in this conversation (Palverse did not grant an Airtable token). Tell the person.')
    q = {k: v for k, v in (query or {}).items() if v not in (None, '')}
    rq = urllib.request.Request(base + '/api/airtable' + path + ('?' + urllib.parse.urlencode(q) if q else ''), method=method,
                                data=json.dumps(body).encode() if body is not None else None,
                                headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'User-Agent': 'palverse-skill-airtable/1'})
    try:
        with urllib.request.urlopen(rq, timeout=120) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b'{}')
        except ValueError: d = {}
        fail('Error: ' + ('the Airtable token for this turn expired; ask the person to send the request again' if e.code == 401 else d.get('error') or f'HTTP {e.code}'), 2)
    except (urllib.error.URLError, TimeoutError) as e: fail(f'Error: Palverse is unreachable ({getattr(e, "reason", e)}). Try again in a minute.', 3)


def records(path, what='records'):
    try: v = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e: fail(f'Cannot read {path} as JSON: {e}')
    if not isinstance(v, list): fail(f'{path} must hold a JSON list of {what}.')
    return v


def seg(*xs): return ''.join('/' + urllib.parse.quote(x, safe='') for x in xs)


def main():
    ap = argparse.ArgumentParser(prog='airtable.py'); sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('whoami'); sub.add_parser('bases')
    sub.add_parser('tables').add_argument('base')
    p = sub.add_parser('list'); p.add_argument('base'); p.add_argument('table')
    for f in ('formula', 'view', 'fields', 'sort', 'offset'): p.add_argument('--' + f, default='')
    p.add_argument('--max', type=int, default=100)
    for name in ('create', 'update'):
        p = sub.add_parser(name); p.add_argument('base'); p.add_argument('table'); p.add_argument('--file', required=True)
    p = sub.add_parser('delete'); p.add_argument('base'); p.add_argument('table'); p.add_argument('--ids', required=True)
    p = sub.add_parser('create-table'); p.add_argument('base'); p.add_argument('name'); p.add_argument('--fields', required=True); p.add_argument('--description', default='')
    p = sub.add_parser('add-fields'); p.add_argument('base'); p.add_argument('table'); p.add_argument('--fields', required=True)
    p = sub.add_parser('rename-field'); p.add_argument('base'); p.add_argument('table'); p.add_argument('field'); p.add_argument('--name', default=''); p.add_argument('--description', default='')
    a = ap.parse_args()
    if a.cmd == 'whoami': d = api('GET', '')
    elif a.cmd == 'bases': d = api('GET', '/bases')
    elif a.cmd == 'tables': d = api('GET', seg('bases', a.base))
    elif a.cmd == 'list': d = api('GET', seg('bases', a.base, a.table), query={'formula': a.formula, 'view': a.view, 'fields': a.fields, 'sort': a.sort, 'offset': a.offset, 'max': a.max})
    elif a.cmd == 'create': d = api('POST', seg('bases', a.base, a.table), {'records': records(a.file)})
    elif a.cmd == 'update': d = api('PATCH', seg('bases', a.base, a.table), {'records': records(a.file)})
    elif a.cmd == 'delete': d = api('DELETE', seg('bases', a.base, a.table), query={'ids': a.ids})
    elif a.cmd == 'create-table': d = api('POST', seg('bases', a.base, 'schema', 'tables'), {'name': a.name, 'description': a.description, 'fields': records(a.fields, 'fields')})
    elif a.cmd == 'add-fields': d = api('POST', seg('bases', a.base, 'schema', 'fields'), {'table': a.table, 'fields': records(a.fields, 'fields')})
    elif a.cmd == 'rename-field': d = api('PATCH', seg('bases', a.base, 'schema', 'fields'), {'table': a.table, 'field': a.field, 'name': a.name, 'description': a.description})
    print(json.dumps(d, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
