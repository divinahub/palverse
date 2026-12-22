#!/usr/bin/env python3
"""A Palverse agent's own tools and MCP servers (docs/agent-self-service.md). Standard library only.

Authenticates with PALVERSE_TOKEN_MANAGE (a short-lived token Palverse mints for each turn, tied to this chat and the role
of the person in it) against PALVERSE_API. Credentials are never passed here: commands that need one print a one-time
secure link for the person instead.

  manage.py status
  manage.py tools [--add ID ...] [--remove ID ...]
  manage.py mcp-add --name N --url URL --auth none|token|oauth [--no-attach]
  manage.py mcp-attach ID | mcp-detach ID | mcp-token ID | mcp-signin ID | mcp-test ID | mcp-delete ID
  manage.py connect airtable|supabase|buffer|speech|email|llm
  manage.py connect-app SLUG       a Composio app (gmail, googledrive, slack, notion…): its sign-in link; the app is ticked for you
  manage.py secret "LABEL"          a secure link for a password or code you must type (then type --secret sec_…)
  manage.py link sec_ID
  manage.py publish PATH [--name NAME]      a file of the workspace -> a public link (https://palverse.io/f/…), up to 100 MB
  manage.py files | unpublish pf_ID         its public files / remove one (the link stops working)
  manage.py skills                          the workspace's own skills (written by its agents), who has them
  manage.py skill-review GITHUB_LINK [--name N]            what a skill on GitHub holds and does (installs nothing)
  manage.py skill-install FOLDER [--name N] [--no-attach]   install a skill folder of the workspace for every agent (ws-<name>)
  manage.py skill-install GITHUB_LINK --sha SHA [--name N] [--no-attach]   install the reviewed commit of a GitHub skill
  manage.py skill-install GITHUB_LINK --sha SHA --pack     install a repo (or folder) of several skills together, as a pack
  manage.py skill-setup PACK SCRIPT [ARG ...]   run a pack's one-time setup script in the sandbox (e.g. kit/setup.sh)
  manage.py skill-setup-status PACK         whether its setup is running, done or failed, and the end of its log
  manage.py skill-remove NAME               delete a workspace skill (every agent loses it)
  manage.py skill-remove-pack PACK          delete a pack, its skills and what its setup downloaded
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

TIMEOUT = 60


def fail(msg, code=1):
    print(msg, file=sys.stderr); sys.exit(code)


def api(method, path='', body=None, raw=None):
    base, token = os.environ.get('PALVERSE_API', '').rstrip('/'), os.environ.get('PALVERSE_TOKEN_MANAGE', '')
    if not base or not token:
        fail('Tool management is not available in this conversation (Palverse did not grant a manage token). Tell the person.')
    data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + '/api/agent/manage' + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/octet-stream' if raw is not None else 'application/json',
        'User-Agent': 'palverse-skill-agent-tools/1'})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r: return json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try: d = json.loads(e.read() or b'{}')
        except ValueError: d = {}
        err = d.get('error') or f'HTTP {e.code}'
        if e.code == 401: err = 'the manage token expired or is invalid; ask the person to send the request again'
        fail(f'Error: {err}', 2)
    except (urllib.error.URLError, TimeoutError) as e:
        fail(f'Error: Palverse is unreachable ({getattr(e, "reason", e)}). Try again in a minute.', 3)


def out(o): print(json.dumps(o, ensure_ascii=False, indent=1))


def is_github(s): return s.startswith(('https://github.com/', 'https://www.github.com/', 'http://github.com/', 'github:'))


def main():
    ap = argparse.ArgumentParser(prog='manage.py'); sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status')
    t = sub.add_parser('tools'); t.add_argument('--add', nargs='*', default=[]); t.add_argument('--remove', nargs='*', default=[])
    m = sub.add_parser('mcp-add'); m.add_argument('--name', required=True); m.add_argument('--url', required=True)
    m.add_argument('--auth', choices=('none', 'token', 'oauth'), required=True); m.add_argument('--no-attach', action='store_true')
    for c in ('mcp-attach', 'mcp-detach', 'mcp-token', 'mcp-signin', 'mcp-test', 'mcp-delete', 'link'): sub.add_parser(c).add_argument('id')
    sub.add_parser('connect').add_argument('tool')
    sub.add_parser('connect-app').add_argument('slug')  # a Composio app the person wants you to use
    sub.add_parser('secret').add_argument('label')  # a password or code to type for this task: a secure link, then its sec_ id
    p = sub.add_parser('publish'); p.add_argument('path'); p.add_argument('--name')  # a file of the workspace -> a public link
    sub.add_parser('files'); sub.add_parser('unpublish').add_argument('id')
    sub.add_parser('skills')
    si = sub.add_parser('skill-install'); si.add_argument('folder'); si.add_argument('--name'); si.add_argument('--no-attach', action='store_true')
    si.add_argument('--sha'); si.add_argument('--pack', action='store_true')
    ss = sub.add_parser('skill-setup'); ss.add_argument('pack'); ss.add_argument('script'); ss.add_argument('args', nargs='*')
    sub.add_parser('skill-setup-status').add_argument('pack'); sub.add_parser('skill-remove-pack').add_argument('pack')
    sr = sub.add_parser('skill-review'); sr.add_argument('link'); sr.add_argument('--name')
    sub.add_parser('skill-remove').add_argument('name')
    a = ap.parse_args()
    if a.cmd == 'skills': return out(api('GET', '/skills'))
    if a.cmd == 'skill-review':
        if not is_github(a.link): fail('skill-review takes a GitHub link (https://github.com/owner/repo/tree/main/path).')
        return out(api('POST', '/skills/review', {'github': a.link, **({'name': a.name} if a.name else {})}))
    if a.cmd == 'skill-install' and is_github(a.folder):
        if not a.sha: fail('Review it first: skill-review ' + a.folder + ' (then install with the --sha it shows).')
        return out(api('POST', '/skills', {'github': a.folder, 'sha': a.sha, 'attach': not a.no_attach, **({'pack': True} if a.pack else {}),
                                           **({'name': a.name} if a.name else {})}))
    if a.cmd == 'skill-setup': return out(api('POST', f'/skills/packs/{a.pack}/setup', {'script': a.script, 'args': a.args}))
    if a.cmd == 'skill-setup-status': return out(api('GET', f'/skills/packs/{a.pack}/setup'))
    if a.cmd == 'skill-remove-pack': return out(api('DELETE', f'/skills/packs/{a.pack}'))
    if a.cmd == 'skill-install':
        f = Path(a.folder)
        if not (f / 'SKILL.md').is_file(): fail(f'{a.folder} has no SKILL.md (give the skill folder in your workspace, e.g. skills/my-skill)')
        rel = os.path.relpath(f.resolve(), Path.cwd().resolve()).replace(os.sep, '/')
        if rel.startswith('..'): fail('The skill folder must be in your workspace.')
        return out(api('POST', '/skills', {'path': rel, 'attach': not a.no_attach, **({'name': a.name} if a.name else {})}))
    if a.cmd == 'skill-remove': return out(api('DELETE', f'/skills/{a.name}'))
    if a.cmd == 'publish':
        f = Path(a.path)
        if not f.is_file(): fail(f'No such file: {a.path} (a path in your workspace)')
        if f.stat().st_size > 100 * 1024 * 1024: fail('Files can be at most 100 MB.')
        name = a.name or f.name
        return out(api('POST', '/files?' + urllib.parse.urlencode({'name': name}), raw=f.read_bytes()))
    if a.cmd == 'files': return out(api('GET', '/files'))
    if a.cmd == 'unpublish': return out(api('DELETE', f'/files/{a.id}'))
    if a.cmd == 'status': out(api('GET'))
    elif a.cmd == 'tools':
        if not a.add and not a.remove: fail('Say what to --add or --remove (ids from status).')
        out(api('PUT', '/tools', {'add': a.add, 'remove': a.remove}))
    elif a.cmd == 'mcp-add': out(api('POST', '/mcp', {'name': a.name, 'url': a.url, 'auth': a.auth, 'attach': not a.no_attach}))
    elif a.cmd == 'mcp-delete': out(api('DELETE', f'/mcp/{a.id}'))
    elif a.cmd == 'link': out(api('GET', f'/links/{a.id}'))
    elif a.cmd == 'secret': out(api('POST', '/secret', {'label': a.label}))
    elif a.cmd == 'connect': out(api('POST', f'/connect/{a.tool}', {}))
    elif a.cmd == 'connect-app': out(api('POST', f'/connect/app/{urllib.parse.quote(a.slug.strip().lower())}', {}))
    else: out(api('POST', f'/mcp/{a.id}/{a.cmd[4:]}', {}))


if __name__ == '__main__':
    main()
