#!/usr/bin/env python3
"""Ask another agent of the workspace for information, or pass it a task, with the approval of its owner (docs/agent-colleagues.md).
Standard library only.

Authenticates with PALVERSE_TOKEN_COLLEAGUES (a short-lived token Palverse mints for each turn) against PALVERSE_API.

  ask.py list
  ask.py ask AGENT "QUESTION"          AGENT: id, name or job; or --question-file PATH
  ask.py task AGENT "TASK"             pass a task to that agent; or --task-file PATH
  ask.py asks                          your recent questions and tasks, and their status
  ask.py allowed                       who may ask without approval
  ask.py revoke AGENT                  withdraw that permission (owner or admin only)
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

TIMEOUT = 60


def fail(msg, code=1):
    print(msg, file=sys.stderr); sys.exit(code)


def api(method, path='', body=None):
    base, token = os.environ.get('PALVERSE_API', '').rstrip('/'), os.environ.get('PALVERSE_TOKEN_COLLEAGUES', '')
    if not base or not token: fail('Asking colleagues is not available in this session (Palverse did not grant a colleagues token). Tell the person.')
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + '/api/agent/colleagues' + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'User-Agent': 'palverse-skill-colleagues/1'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b'{}')
        except ValueError: d = {}
        err = d.get('error') or f'HTTP {e.code}'
        if e.code == 401: err = 'the colleagues token expired or is invalid; ask the person to send the request again'
        fail(f'Error: {err}', 2)
    except (urllib.error.URLError, TimeoutError) as e:
        fail(f'Error: Palverse is unreachable ({getattr(e, "reason", e)}). Try again in a minute.', 3)


def out(o): print(json.dumps(o, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(prog='ask.py'); sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list'); sub.add_parser('asks'); sub.add_parser('allowed')
    a = sub.add_parser('ask'); a.add_argument('agent'); a.add_argument('question', nargs='?'); a.add_argument('--question-file')
    t = sub.add_parser('task'); t.add_argument('agent'); t.add_argument('task', nargs='?'); t.add_argument('--task-file')
    sub.add_parser('revoke').add_argument('agent')
    o = ap.parse_args()
    if o.cmd == 'list':
        team, allowed = api('GET'), api('GET', '/allowed')
        out(team | {'i_may_ask_without_approval': allowed.get('i_may_ask_without_approval', [])})
    elif o.cmd == 'asks': out(api('GET', '/asks'))
    elif o.cmd == 'allowed': out(api('GET', '/allowed'))
    elif o.cmd == 'revoke': out(api('DELETE', '/allowed/' + urllib.parse.quote(o.agent, safe='')))
    elif o.cmd == 'task':
        t = Path(o.task_file).read_text(encoding='utf-8') if o.task_file else o.task
        if not t: fail('Give the task (in quotes) or --task-file PATH.')
        out(api('POST', '/task', {'to': o.agent, 'task': t}))
    else:
        q = Path(o.question_file).read_text(encoding='utf-8') if o.question_file else o.question
        if not q: fail('Give the question (in quotes) or --question-file PATH.')
        out(api('POST', '/ask', {'to': o.agent, 'question': q}))


if __name__ == '__main__':
    main()
