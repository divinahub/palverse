"""Platform console (the Palverse master workspace, platform owner only): every workspace's owner email, access, plan and permissions.

Permissions are stored on the tenant as `perms`; anything not set falls back to the default below, so existing workspaces keep
working as before. Shell is per workspace: off, full, or only chosen commands (sent to the agent host as Bash(<cmd>:*) rules).
"""
import re

# 2026-12-14: the apps a workspace may turn on (Tools); each brings tools its agents can be given. Facebook Post Writer retired.
HIRES = (('sitebuilder', 'Website Builder'), ('insights', 'Customer Insights'), ('videomaker', 'Video Maker'), ('transcripts', 'Video Transcriber'))
CHANNELS = (('telegram', 'Telegram'), ('whatsapp', 'WhatsApp'), ('zalo', 'Zalo'), ('facebook', 'Facebook'), ('ingest', 'Ingest API'))
BRAINS = (('pool', 'Own brain pool'), ('custom_agents', 'Custom AI agents'), ('tools', 'Tools & skills'), ('mcp', 'MCP servers'),
          ('chrome', 'Chrome browser tools'))  # 2026-12-21: off for free sign-ups (FREE_PERMS)
# A free Palverse Cloud sign-up (app.py self_signup) starts with these saved: no Chrome, no Video Maker or Video Transcriber.
FREE_PERMS = {'hire': {'videomaker': False, 'transcripts': False}, 'brains': {'chrome': False}}
# Skills that come with a permission: a workspace without it neither sees nor runs them (staff_wiring.skills_catalog).
SKILL_GATES = {'remote-chrome': ('brains', 'chrome'), 'browser': ('brains', 'chrome'),
               'video-maker': ('hire', 'videomaker'), 'images': ('hire', 'videomaker'), 'speech': ('hire', 'videomaker'),
               'transcriber': ('hire', 'transcripts')}
PACKAGES = ()
def skill_ok(p, sid):
    g = SKILL_GATES.get(sid)
    return not g or bool((p.get(g[0]) or {}).get(g[1]))
# The workspace owner's own use of paired computers from Computers (devices.owner_action, desktop_view). Off until the console turns it on.
COMPUTERS = (('desktop', 'Remote Desktop & screenshots'), ('cli', 'Command line (CLI)'))
# Shell commands offered in the console, by group. A command allows that program with any arguments (Bash(<cmd>:*)).
SHELL_GROUPS = (
    ('files', 'Files', ('ls', 'cat', 'head', 'tail', 'cp', 'mv', 'mkdir', 'touch', 'find', 'wc', 'du', 'tar', 'zip', 'unzip')),
    ('text', 'Text', ('grep', 'sed', 'awk', 'sort', 'uniq', 'cut', 'diff', 'jq', 'echo')),
    ('git', 'Git', ('git',)),
    ('python', 'Python', ('python3', 'pip3')),
    ('node', 'Node.js', ('node', 'npm', 'npx')),
    ('network', 'Network', ('curl', 'wget', 'ping', 'dig')),
    ('media', 'Media', ('ffmpeg', 'ffprobe', 'convert')),
    ('system', 'System (risky)', ('rm', 'chmod', 'ps', 'kill', 'systemctl', 'apt-get', 'docker')),
)
CMD_RE = re.compile(r'[a-z0-9][a-z0-9._+-]{0,39}')
SHELL_MODES = ('off', 'list', 'full')
PLAN_UNLIMITED = 'unlimited'


def catalog():
    return {'hire': [{'id': k, 'label': v} for k, v in HIRES], 'channels': [{'id': k, 'label': v} for k, v in CHANNELS],
            'brains': [{'id': k, 'label': v} for k, v in BRAINS], 'computers': [{'id': k, 'label': v} for k, v in COMPUTERS],
            'packages': [{'id': k, 'label': v} for k, v in PACKAGES],
            'shell_groups': [{'id': g, 'label': l, 'commands': list(c)} for g, l, c in SHELL_GROUPS]}


def effective(saved, exempt):
    """Permissions in force: what the console saved, else the default (our own workspaces get everything, Shell included)."""
    p = saved if isinstance(saved, dict) else {}
    pick = lambda sec, keys, default: {k: bool((p.get(sec) or {}).get(k, default(k))) for k, _ in keys}
    sh = p.get('shell') if isinstance(p.get('shell'), dict) else {}
    mode = sh.get('mode') if sh.get('mode') in SHELL_MODES else ('full' if exempt else 'off')
    cmds = sorted({c for c in sh.get('commands') or [] if isinstance(c, str) and CMD_RE.fullmatch(c)})
    return {'hire': pick('hire', HIRES, lambda k: True),
            'channels': pick('channels', CHANNELS, lambda k: k == 'telegram' or exempt),  # before the console: other channels were ours only
            'brains': pick('brains', BRAINS, lambda k: True),
            'computers': pick('computers', COMPUTERS, lambda k: False),  # every workspace, ours included
            'packages': pick('packages', PACKAGES, lambda k: exempt),  # granted in the console; our own workspaces have them
            'shell': {'mode': mode, 'commands': cmds if mode == 'list' else []},
            'sandbox': not exempt}  # customer workspaces' agent turns run in a sandbox on the agent host; ours on the host itself


def clean(body):
    """A console save -> what is stored (unknown keys dropped, Shell commands checked)."""
    if not isinstance(body, dict): raise ValueError('Send the permissions as an object.')
    out = {}
    for sec, keys in (('hire', HIRES), ('channels', CHANNELS), ('brains', BRAINS), ('computers', COMPUTERS), ('packages', PACKAGES)):
        v = body.get(sec)
        if isinstance(v, dict): out[sec] = {k: bool(v[k]) for k, _ in keys if k in v}
    sh = body.get('shell')
    if isinstance(sh, dict):
        if sh.get('mode') not in SHELL_MODES: raise ValueError('Shell must be off, list or full.')
        cmds = sh.get('commands') or []
        if not isinstance(cmds, list) or len(cmds) > 200 or not all(isinstance(c, str) and CMD_RE.fullmatch(c) for c in cmds):
            raise ValueError('Shell commands are program names such as git or python3 (letters, digits, . _ + -).')
        if sh['mode'] == 'list' and not cmds: raise ValueError('Pick at least one command, or turn Shell off.')
        out['shell'] = {'mode': sh['mode'], 'commands': sorted(set(cmds)) if sh['mode'] == 'list' else []}
    return out


async def perms(A, T):
    t = await A.TEN.find_one({'id': T}, {'_id': 0, 'perms': 1}) or {}
    return effective(t.get('perms'), await A.plan_exempt(T))


async def allowed(A, T, sec, key):
    return (await perms(A, T))[sec].get(key, False)


async def suspended(A, T):
    return bool((await A.TEN.find_one({'id': T}, {'_id': 0, 'suspended': 1}) or {}).get('suspended'))


async def row(A, t):
    T = t['id']; ex = await A.plan_exempt(T)
    acct = {}
    return {'id': T, 'name': t.get('name') or T, 'owner_email': t.get('owner_email') or '', 'created': t.get('created'),
            'suspended': bool(t.get('suspended')), 'admin': T == A.ADMIN_T, 'unlimited': ex,
            'plan': PLAN_UNLIMITED if t.get('plan_exempt') else acct.get('plan', 'free'),
            'members': await A.MEM.count_documents({'tenant_id': T, 'status': 'active'}),
            'staff': len(A.tbots(T)), 'perms': effective(t.get('perms'), ex)}


async def api(A, req, p, method, email):
    """/api/admin/tenants... (the caller already checked: platform owner)."""
    J = A.J
    if p == '/api/admin/tenants' and method == 'GET':
        rows = [await row(A, t) async for t in A.TEN.find({}, {'_id': 0}).sort('created', -1)]
        plans = [{'id': PLAN_UNLIMITED, 'name': 'No limits'}]
        return J(200, {'tenants': rows, 'plans': plans, 'catalog': catalog()})
    m = re.fullmatch(r'/api/admin/tenants/([a-z0-9-]{1,64})/(owner|access|plan|perms)', p)
    if not m or method != 'PUT': return None
    T, what = m[1], m[2]
    t = await A.TEN.find_one({'id': T}, {'_id': 0})
    if not t: return J(404, {'error': 'unknown workspace'})
    o = await A.jbody(req) or {}; o = o if isinstance(o, dict) else {}
    n = A.now_ms()
    if what == 'owner':
        em = A._s(o.get('email'), 254).lower(); old_role = o.get('old_role') or 'admin'
        if not A.EMAIL_RE.match(em): return J(400, {'error': 'Enter a valid email.'})
        if old_role not in ('admin', 'member', 'remove'): return J(400, {'error': 'old_role must be admin, member or remove'})
        if T == A.ADMIN_T: return J(409, {'error': 'The Palverse master workspace keeps its owner.'})
        old = (t.get('owner_email') or '').lower()
        await A.TEN.update_one({'id': T}, {'$set': {'owner_email': em, 'owner_changed': n, 'owner_changed_by': email}})
        await A.MEM.update_one({'tenant_id': T, 'email': em}, {'$set': {'role': 'owner', 'status': 'active'},
                               '$setOnInsert': {'tenant_id': T, 'email': em, 'invited_by': email, 'created': n}}, upsert=True)
        if old and old != em:
            if old_role == 'remove': await A.MEM.delete_one({'tenant_id': T, 'email': old, 'role': 'owner'})
            else: await A.MEM.update_one({'tenant_id': T, 'email': old, 'role': 'owner'}, {'$set': {'role': old_role}})
        print('console: owner changed', T, flush=True)
    elif what == 'access':
        if T == A.ADMIN_T and o.get('suspended'): return J(409, {'error': 'The Palverse master workspace cannot be suspended.'})
        await A.TEN.update_one({'id': T}, {'$set': {'suspended': bool(o.get('suspended')), 'suspended_at': n, 'suspended_by': email}})
    else:
        try: pv = clean(o)
        except ValueError as e: return J(400, {'error': str(e)})
        saved = dict(t.get('perms') or {}); saved.update(pv)
        await A.TEN.update_one({'id': T}, {'$set': {'perms': saved, 'perms_updated': n, 'perms_by': email}})
        if 'shell' in pv:  # its agents are told in their chats (staff_wiring.announce)
            try:
                import staff_wiring as SW
                await SW.announce_shell(A, T, (t.get('perms') or {}).get('shell'), pv['shell'], email)
            except Exception as e: print('console: shell notice', T, type(e).__name__, e, flush=True)  # never fails the save
        print('console: permissions', T, sorted(pv), flush=True)
    return J(200, await row(A, await A.TEN.find_one({'id': T}, {'_id': 0})))
