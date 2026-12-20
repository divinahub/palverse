#!/usr/bin/env python3
"""Automations for a Palverse agent: its own scheduled tasks (docs/agent-automations.md). Standard library only.

Authenticates with PALVERSE_TOKEN_AUTOMATION (a short-lived token Palverse mints for each turn, tied to this chat) against
PALVERSE_API. Each automation runs its prompt in this chat on schedule, and the reply goes to this chat.

  auto.py list                                                  the agent's automations
  auto.py show <au_id>
  auto.py add --name N --prompt P (--cron "0 9 * * 1-5" | --at "2026-12-24 09:00") --tz Asia/Ho_Chi_Minh
  auto.py edit <au_id> [--name N] [--prompt P] [--cron C | --at T] [--tz Z]
  auto.py pause <au_id> | resume <au_id>
  auto.py run <au_id>                                           run it once now (after this reply)
  auto.py delete <au_id>
  auto.py add --name N --prompt P --webhook <wh_id>              a handler: runs on each event of that webhook (docs/agent-webhooks.md)

  auto.py webhook-list | webhook-add --name N [--notify each|off] | webhook-show <wh_id> | webhook-events <wh_id> [--limit N]
  auto.py webhook-event <wh_id> <we_id> | webhook-notify <wh_id> each|off | webhook-on|off <wh_id>
  auto.py webhook-rotate <wh_id> | webhook-delete <wh_id>

  auto.py event-list [--from 2026-12-01] [--to 2026-12-31]       your events on the workspace calendar (docs/agent-calendar.md)
  auto.py event-add --title T --start "2026-12-24[ 09:00]" [--end …] [--tz Z] [--label L]… [--notes N]
  auto.py event-edit <ev_id> [same options; --end "" removes the end, --label "" removes the labels] | event-delete <ev_id>
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

TIMEOUT = 30


def fail(msg, code=1):
    print(msg, file=sys.stderr); sys.exit(code)


def api(method, path='', body=None, root='/api/agent/automations'):
    base, token = os.environ.get('PALVERSE_API', '').rstrip('/'), os.environ.get('PALVERSE_TOKEN_AUTOMATION', '')
    if not base or not token:
        fail('Automations are not available in this conversation (Palverse did not grant an automation token). Tell the person.')
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + root + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'User-Agent': 'palverse-skill-automations/1'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b'{}')
        except ValueError: d = {}
        err = d.get('error') or f'HTTP {e.code}'
        if e.code == 401: err = 'the automation token expired or is invalid; ask the person to send the request again'
        fail(f'Error: {err}', 2)
    except (urllib.error.URLError, TimeoutError) as e:
        fail(f'Error: Palverse is unreachable ({getattr(e, "reason", e)}). Try again in a minute.', 3)


def out(o): print(json.dumps(o, ensure_ascii=False, indent=1))


def text(args):
    if getattr(args, 'prompt_file', None): return Path(args.prompt_file).read_text(encoding='utf-8')
    return args.prompt


def hook(method, path='', body=None): return api(method, path, body, '/api/agent/webhooks')


def main():
    ap = argparse.ArgumentParser(prog='auto.py'); sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    for c in ('show', 'pause', 'resume', 'run', 'delete'): sub.add_parser(c).add_argument('id')
    for c in ('add', 'edit'):
        p = sub.add_parser(c)
        if c == 'edit': p.add_argument('id')
        p.add_argument('--name', required=c == 'add')
        g = p.add_mutually_exclusive_group(required=c == 'add'); g.add_argument('--prompt'); g.add_argument('--prompt-file')
        w = p.add_mutually_exclusive_group(required=c == 'add'); w.add_argument('--cron'); w.add_argument('--at'); w.add_argument('--webhook')
        p.add_argument('--tz')
    # webhooks: secret URLs outside services call; each call is logged, can notify this chat, and can run a handler (add --webhook)
    sub.add_parser('webhook-list')
    p = sub.add_parser('webhook-add'); p.add_argument('--name', required=True); p.add_argument('--notify', choices=('off', 'each'), default='each')
    for c in ('webhook-show', 'webhook-rotate', 'webhook-delete', 'webhook-on', 'webhook-off'): sub.add_parser(c).add_argument('id')
    p = sub.add_parser('webhook-notify'); p.add_argument('id'); p.add_argument('mode', choices=('off', 'each'))
    p = sub.add_parser('webhook-events'); p.add_argument('id'); p.add_argument('--limit', type=int, default=20)
    p = sub.add_parser('webhook-event'); p.add_argument('id'); p.add_argument('event')
    # events on the workspace calendar: nothing runs, people see them in Tools → Calendar
    p = sub.add_parser('event-list'); p.add_argument('--from', dest='start'); p.add_argument('--to', dest='end')
    sub.add_parser('event-delete').add_argument('id')
    for c in ('event-add', 'event-edit'):
        p = sub.add_parser(c)
        if c == 'event-edit': p.add_argument('id')
        p.add_argument('--title', required=c == 'event-add'); p.add_argument('--start', required=c == 'event-add')
        for x in ('--end', '--tz', '--notes'): p.add_argument(x)
        p.add_argument('--label', action='append', dest='labels')
    a = ap.parse_args()
    if a.cmd.startswith('event-'):
        c, cal = a.cmd[6:], '/calendar'
        if c == 'list':
            q = urllib.parse.urlencode({k: v for k, v in (('from', a.start), ('to', a.end)) if v})
            return out(api('GET', cal + ('?' + q if q else '')))
        if c == 'delete': api('DELETE', f'{cal}/{a.id}'); return print(f'Deleted {a.id}.')
        if c == 'add' and len(a.start.strip()) > 10 and not a.tz: fail('--tz is required for an event at a time (e.g. Asia/Ho_Chi_Minh)')
        body = {k: getattr(a, k) for k in ('title', 'start', 'end', 'tz', 'notes', 'labels') if getattr(a, k) is not None}
        return out(api('POST', cal, body)['event'] if c == 'add' else api('PUT', f'{cal}/{a.id}', body)['event'])
    if a.cmd.startswith('webhook-'):
        c = a.cmd[8:]
        if c == 'list': out(hook('GET'))
        elif c == 'add': out(hook('POST', '', {'name': a.name, 'notify': a.notify}))
        elif c == 'show': out(hook('GET', f'/{a.id}'))
        elif c == 'delete': hook('DELETE', f'/{a.id}'); print(f'Deleted {a.id} (its handler and events too).')
        elif c == 'rotate': out(hook('PUT', f'/{a.id}', {'rotate': True}))
        elif c in ('on', 'off'): out(hook('PUT', f'/{a.id}', {'enabled': c == 'on'}))
        elif c == 'notify': out(hook('PUT', f'/{a.id}', {'notify': a.mode}))
        elif c == 'events': out(hook('GET', f'/{a.id}/events?limit={a.limit}'))
        elif c == 'event': out(hook('GET', f'/{a.id}/events/{a.event}'))
        return
    if a.cmd == 'add' and not a.webhook and not a.tz: fail('--tz is required for a scheduled automation (e.g. Asia/Ho_Chi_Minh)')
    if a.cmd == 'list': out(api('GET'))
    elif a.cmd == 'show': out(api('GET', f'/{a.id}')['automation'])
    elif a.cmd == 'delete': api('DELETE', f'/{a.id}'); print(f'Deleted {a.id}.')
    elif a.cmd == 'run': print(api('POST', f'/{a.id}/run')['note'])
    elif a.cmd in ('pause', 'resume'): out(api('PUT', f'/{a.id}', {'enabled': a.cmd == 'resume'})['automation'])
    else:
        body = {k: v for k, v in (('name', a.name), ('prompt', text(a)), ('cron', a.cron), ('at', a.at), ('tz', a.tz), ('webhook', a.webhook)) if v is not None}
        out(api('POST', '', body)['automation'] if a.cmd == 'add' else api('PUT', f'/{a.id}', body)['automation'])


if __name__ == '__main__':
    main()
