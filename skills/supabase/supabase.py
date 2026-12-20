#!/usr/bin/env python3
"""Supabase for a Palverse agent, through the Palverse API (api-py/data_tools.py). Standard library only.
Palverse holds the workspace's Supabase key; this script authenticates with PALVERSE_TOKEN_SUPABASE (one turn only)."""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path


def fail(msg, code=1):
    print(msg, file=sys.stderr); sys.exit(code)


def api(method, path, body=None, query=None):
    base, token = os.environ.get('PALVERSE_API', '').rstrip('/'), os.environ.get('PALVERSE_TOKEN_SUPABASE', '')
    if not base or not token: fail('Supabase is not available in this conversation (Palverse did not grant a Supabase token). Tell the person.')
    q = {k: v for k, v in (query or {}).items() if v not in (None, '')}
    rq = urllib.request.Request(base + '/api/supabase' + path + ('?' + urllib.parse.urlencode(q) if q else ''), method=method,
                                data=json.dumps(body).encode() if body is not None else None,
                                headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'User-Agent': 'palverse-skill-supabase/1'})
    try:
        with urllib.request.urlopen(rq, timeout=120) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b'{}')
        except ValueError: d = {}
        fail('Error: ' + ('the Supabase token for this turn expired; ask the person to send the request again' if e.code == 401 else d.get('error') or f'HTTP {e.code}'), 2)
    except (urllib.error.URLError, TimeoutError) as e: fail(f'Error: Palverse is unreachable ({getattr(e, "reason", e)}). Try again in a minute.', 3)


def load(path, kind):
    try: v = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e: fail(f'Cannot read {path} as JSON: {e}')
    if not isinstance(v, kind): fail(f'{path} must hold a JSON {"list of objects" if kind is list else "object"}.')
    return v


def main():
    ap = argparse.ArgumentParser(prog='supabase.py'); sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('whoami'); sub.add_parser('tables')
    p = sub.add_parser('select'); p.add_argument('table'); p.add_argument('--query', default=''); p.add_argument('--limit', type=int, default=100)
    p = sub.add_parser('insert'); p.add_argument('table'); p.add_argument('--file', required=True)
    p = sub.add_parser('update'); p.add_argument('table'); p.add_argument('--query', required=True); p.add_argument('--file', required=True)
    p = sub.add_parser('delete'); p.add_argument('table'); p.add_argument('--query', required=True)
    p = sub.add_parser('rpc'); p.add_argument('function'); p.add_argument('--file')
    a = ap.parse_args()
    t = lambda: '/tables/' + urllib.parse.quote(a.table, safe='')
    if a.cmd == 'whoami': d = api('GET', '')
    elif a.cmd == 'tables': d = api('GET', '/tables')
    elif a.cmd == 'select':
        qs = a.query.strip().lstrip('?'); qs = (qs + '&' if qs else '') + f'limit={max(1, min(1000, a.limit))}'
        d = api('GET', t(), query={'query': qs})
    elif a.cmd == 'insert': d = api('POST', t(), {'rows': load(a.file, list)})
    elif a.cmd == 'update': d = api('PATCH', t(), {'values': load(a.file, dict)}, query={'query': a.query})
    elif a.cmd == 'delete': d = api('DELETE', t(), query={'query': a.query})
    elif a.cmd == 'rpc': d = api('POST', '/rpc/' + urllib.parse.quote(a.function, safe=''), {'args': load(a.file, dict) if a.file else {}})
    print(json.dumps(d, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
