#!/usr/bin/env python3
"""The workspace's AI team, for the Business Owner agent (docs/agent-self-service.md). Standard library only.

Authenticates with PALVERSE_TOKEN_TEAM (a short-lived token Palverse mints for each turn of the Business Owner agent only)
against PALVERSE_API.

  team.py list
  team.py add --name N [--role JOB] [--tools ID ...] [--brain BRAIN_ID] [--instructions-file PATH]
  team.py telegram AGENT_ID                 a secure link for the agent's Telegram bot token
"""
import argparse, json, os, sys, urllib.error, urllib.request
from pathlib import Path

TIMEOUT = 90


def fail(msg, code=1):
    print(msg, file=sys.stderr); sys.exit(code)


def api(method, path='', body=None):
    base, token = os.environ.get('PALVERSE_API', '').rstrip('/'), os.environ.get('PALVERSE_TOKEN_TEAM', '')
    if not base or not token:
        fail('Team management is only for the Business Owner agent (Palverse did not grant a team token). Tell the person.')
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + '/api/agent/team' + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'User-Agent': 'palverse-skill-agent-team/1'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b'{}')
        except ValueError: d = {}
        err = d.get('error') or f'HTTP {e.code}'
        if e.code == 401: err = 'the team token expired or is invalid; ask the person to send the request again'
        fail(f'Error: {err}', 2)
    except (urllib.error.URLError, TimeoutError) as e:
        fail(f'Error: Palverse is unreachable ({getattr(e, "reason", e)}). Try again in a minute.', 3)


def out(o): print(json.dumps(o, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(prog='team.py'); sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    a = sub.add_parser('add'); a.add_argument('--name', required=True); a.add_argument('--role'); a.add_argument('--tools', nargs='*', default=[])
    a.add_argument('--brain'); a.add_argument('--instructions-file')
    sub.add_parser('telegram').add_argument('id')
    o = ap.parse_args()
    if o.cmd == 'list': out(api('GET'))
    elif o.cmd == 'telegram': out(api('POST', f'/{o.id}/telegram', {}))
    else:
        body = {'name': o.name, 'tools': o.tools}
        if o.role: body['role'] = o.role
        if o.brain: body['brain'] = o.brain
        if o.instructions_file: body['instructions'] = Path(o.instructions_file).read_text(encoding='utf-8')
        out(api('POST', '', body))


if __name__ == '__main__':
    main()
