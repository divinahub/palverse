"""Stdio MCP adapter for the turn's approved Python skills. Mounted read-only."""
import json
import subprocess
import sys
from pathlib import Path


def call(scripts, commands, params, manuals=None):
    name = params['name']
    args = params.get('arguments') or {}
    if name == 'shell':
        command = args['command']
        if command not in commands:
            raise ValueError('Program not enabled')
        prefix = [command]
    elif name == 'instructions':  # any enabled skill's manual, with or without a script
        skill = args['skill']
        path = (manuals or {}).get(skill) or (str(Path(scripts[skill]).parent / 'SKILL.md') if skill in scripts else None)
        if not path: raise ValueError(f'{skill} is not one of your skills')
        return Path(path).read_text(encoding='utf8'), False
    else:
        script = Path(scripts[args['skill']])
        if name != 'run':
            raise ValueError('Unknown tool')
        prefix = [sys.executable, str(script)]
    argv = args.get('argv')
    if not isinstance(argv, list) or not all(isinstance(x, str) for x in argv):
        raise ValueError('Expected a list of string arguments')
    result = subprocess.run([*prefix, *argv], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    return result.stdout.decode('utf8', 'replace')[:60000] or f'Exit {result.returncode}', bool(result.returncode)


def serve(scripts, commands, manuals=None):
    manuals = manuals or {}
    tools = []
    if scripts or manuals:  # the manuals of every enabled skill (some, like composio, work through MCP tools and have no script)
        tools.append({'name': 'instructions', 'description': 'Read an enabled Palverse skill manual (SKILL.md) before using it.',
                      'inputSchema': {'type': 'object', 'properties': {'skill': {'type': 'string', 'enum': sorted(set(scripts) | set(manuals))}}, 'required': ['skill']}})
    if scripts:
        tools.append({'name': 'run', 'description': 'Run an enabled Palverse skill. Pass only arguments after the script name, one string per argument.',
                      'inputSchema': {'type': 'object', 'properties': {'skill': {'type': 'string', 'enum': sorted(scripts)}, 'argv': {'type': 'array', 'items': {'type': 'string'}}},
                                      'required': ['skill', 'argv']}})
    if commands:
        tools.append({'name': 'shell', 'description': 'Run one workspace-approved program with literal arguments.',
                      'inputSchema': {'type': 'object', 'required': ['command', 'argv'], 'properties': {
                          'command': {'type': 'string', 'enum': commands},
                          'argv': {'type': 'array', 'items': {'type': 'string'}}}}})
    for line in sys.stdin:
        req = json.loads(line)
        if 'id' not in req:
            continue
        reply = {'jsonrpc': '2.0', 'id': req['id']}
        method, params = req['method'], req.get('params', {})
        if method == 'initialize':
            reply['result'] = {'protocolVersion': params['protocolVersion'], 'capabilities': {'tools': {}},
                               'serverInfo': {'name': 'palverse_skills', 'version': '1'}}
        elif method == 'ping':
            reply['result'] = {}
        elif method == 'tools/list':
            reply['result'] = {'tools': tools}
        elif method == 'tools/call':
            try:
                text, failed = call(scripts, commands, params, manuals)
            except (KeyError, TypeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
                text, failed = str(exc), True
            reply['result'] = {'content': [{'type': 'text', 'text': text}], 'isError': failed}
        else:
            reply['error'] = {'code': -32601, 'message': 'Method not found'}
        print(json.dumps(reply), flush=True)


if __name__ == '__main__':
    serve(json.loads(sys.argv[1]), json.loads(sys.argv[2]), json.loads(sys.argv[3]) if len(sys.argv) > 3 else None)
