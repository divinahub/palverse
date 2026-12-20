"""Agent skills and permissions (docs/agent-skills.md).

A *permission* is a raw tool grant defined here in code (`shell`), or a tool a role brings (`website`).
A *skill* is a folder in the skills directory (RA_SKILLS_DIR, deployed from the repo's `skills/`):

    skills/<id>/SKILL.md       standard Claude skill: front matter `name` (= <id>) and `description`, then the instructions
    skills/<id>/palverse.json  the Palverse policy: label, tools, the exact commands it may run, ...
    skills/<id>/...            its scripts

Adding a skill = adding a folder and deploying it; no code changes. Every manifest is validated on load and a skill that fails
validation is not offered (its error is listed in the catalog), so a bad manifest can never widen what an agent may run.
In SKILL.md and palverse.json, `{dir}` stands for the skill's folder on the agent host.

*Workspace skills* (docs/agent-skills.md → Workspace skills) are written in a workspace and shared by its agents: an owner or admin
asks an agent in a chat, which installs a folder of its own workspace (install_tenant). They live in <data>/tenant-skills/<tenant>/<name>/,
are offered as the tool `ws-<name>` to that workspace's agents only, and get a narrower policy: their own commands and files, no
Palverse grants, hooks, MCP secrets or host programs (TENANT_RULES). palverse.json is optional for them (a plain Claude skill)."""
import hashlib, json, os, re, shutil, tempfile
from pathlib import Path

SKILLS_DIR = os.environ.get('RA_SKILLS_DIR') or os.path.join(os.environ.get('SB_HOME', '/opt/palverse-sitebuilder'), 'skills')
# Tokens for skills that connect a remote MCP server: <MCP_SECRETS>/<secret>.token on the agent host, never in the repo.
# The secrets folder is in remote_agents.PROTECTED_READS, so agents cannot read it.
MCP_SECRETS = os.environ.get('RA_MCP_SECRETS') or os.path.join(os.environ.get('SB_HOME', '/opt/palverse-sitebuilder'), 'secrets', 'mcp')

# Raw tool grants. Shell = root on the agent host (docs/agent-standard.md: platform owner only until it runs in a sandbox).
PERMISSIONS = {
    'shell': {'label': 'Shell', 'summary': 'a shell on the agent host', 'risk': 'high',
              'help': 'Shell has root access on the agent host.',
              'tools': ['Bash', 'Read', 'Write', 'Edit', 'Glob', 'Grep', 'WebFetch', 'WebSearch', 'TodoWrite'],
              'allow': ['Bash', 'Read', 'Write', 'Edit', 'Glob', 'Grep', 'WebFetch', 'WebSearch', 'TodoWrite']},
}
# Tools a role brings (not chosen in the UI). Website Builder: Palverse publishes work/sites/<site>/ after the turn.
ROLE_TOOLS = {'website': {'tools': [], 'allow': []}}

ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{1,39}$')
SKILL_TOOLS = {'Bash', 'Read'}  # a skill runs its own commands and reads its own files; nothing broader
GRANTS = {'mail', 'video', 'image', 'speech', 'automation', 'drive', 'airtable', 'supabase', 'chrome', 'manage', 'team', 'colleagues', 'issues', 'desktop', 'insights', 'transcripts'}             # Palverse API scopes a skill may receive a short-lived token for (PALVERSE_TOKEN_<SCOPE>)
HOOKS = {'browse_url', 'screenshot'}  # shared behaviours a skill opts into
RISKS = ('low', 'medium', 'high')
SAFE_RULES = {'Bash(sleep:*)'}
WORD_RE = re.compile(r'^(?:[A-Za-z]:)?[A-Za-z0-9._/-]+$')
ENV_VALUE_RE = re.compile(r'^[A-Za-z0-9_.:/=+-]{1,600}$')
MCP_URL_RE = re.compile(r'^https://[A-Za-z0-9.-]+(:\d+)?(/[A-Za-z0-9._~/-]*)?$')
SECRET_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,39}$')
TOKEN_RE = re.compile(r'^[!-~]{1,4096}$')
HEADER_RE = re.compile(r'^[A-Za-z][A-Za-z0-9-]{1,39}$')
posix = lambda p: re.sub(r'^([A-Za-z]):/', lambda m: '/' + m[1].lower() + '/', p)  # D:/x -> /d/x, how Claude Code matches Windows paths
is_abs = lambda w: w.startswith('/') or bool(re.match(r'^[A-Za-z]:/', w))  # (a drive letter only for local tests on Windows)


class SkillError(ValueError): pass


TENANT_PREFIX = 'ws-'  # a workspace skill's tool id: ws-<name>; system skill folders may not use it
TENANT_NAME_RE = re.compile(r'^[a-z0-9][a-z0-9-]{1,36}$')
TENANT_MAX_SKILLS, TENANT_MAX_FILES, TENANT_MAX_BYTES, TENANT_MAX_FILE = 40, 200, 5 * 1024 * 1024, 2 * 1024 * 1024
# A skill pack: a repo (or a folder of it) of several skills that share files (e.g. a kit/ next to skills/), installed whole so
# their relative paths keep working, in <tenant>/_packs/<pack>/ with its record <tenant>/_packs/<pack>.json (docs/agent-skills.md → Skill packs).
PACK_MAX_FILES, PACK_MAX_BYTES, PACK_MAX_FILE = 3000, 60 * 1024 * 1024, 25 * 1024 * 1024
PACKS = '_packs'
TENANT_MAX_PACKS = 3
# Where a pack's setup puts what it downloads (browsers, npm and other caches): <pack>/.cache, kept between turns and updates.
PACK_ENV = lambda root: {'PLAYWRIGHT_BROWSERS_PATH': f'{root}/.cache/ms-playwright', 'npm_config_cache': f'{root}/.cache/npm',
                         'PUPPETEER_CACHE_DIR': f'{root}/.cache/puppeteer'}  # anything else in ~/.cache: the workspace's home cache (remote_agents.home_cache)
TENANT_RULES = 'workspace skills cannot have grants, hooks, requires or an MCP server (use manage.py mcp-add for a server)'
tenant_id_of = lambda name: TENANT_PREFIX + name
is_tenant_id = lambda t: isinstance(t, str) and t.startswith(TENANT_PREFIX) and bool(TENANT_NAME_RE.match(t[len(TENANT_PREFIX):]))


def bash_rule_ok(rule, own=None, requires=()):
    """Only `Bash(<exact command prefix>:*)` where the command is an absolute path (optionally run by python3/python):
    no wildcards, no shell syntax, no parent paths. `Bash(sleep:*)` is the one plain command allowed.
    With `own` (the skill folder): every absolute path in the command is in that folder or declared in `requires`,
    except a Python interpreter, so a manifest cannot quietly allow an arbitrary program such as /bin/rm."""
    if rule in SAFE_RULES: return True
    m = re.fullmatch(r'Bash\((.+):\*\)', rule)
    if not m: return False
    words = m[1].split(' ')
    if not all(WORD_RE.match(w) and '..' not in w for w in words): return False
    first = words[0]
    if not (is_abs(first) or (first in ('python3', 'python') and len(words) > 1 and is_abs(words[1]))): return False
    if own is None: return True
    declared = lambda w: w.startswith(own.rstrip('/') + '/') or w in requires or re.search(r'/python3?(\.\d+)?$', w)
    return all(declared(w) for w in words if is_abs(w))


def front_matter(text):
    m = re.match(r'\A---\s*\n(.*?)\n---\s*\n?', text, re.S)
    if not m: return {}, text
    meta = {}
    for line in m[1].splitlines():
        k, sep, v = line.partition(':')
        if sep and re.fullmatch(r'[A-Za-z_-]+', k.strip()): meta[k.strip()] = v.strip().strip('"\'')
    return meta, text[m.end():]


def load_one(folder, tenant=False):
    sid = folder.name
    if tenant:
        if not TENANT_NAME_RE.match(sid): raise SkillError('a skill name is 2-37 lowercase letters, digits and dashes')
    elif not ID_RE.match(sid) or sid in PERMISSIONS or sid in ROLE_TOOLS or sid.startswith(TENANT_PREFIX): raise SkillError('invalid skill id')
    try:
        md = (folder / 'SKILL.md').read_bytes()
        js = (folder / 'palverse.json').read_bytes() if not tenant or (folder / 'palverse.json').exists() else b'{}'  # a plain Claude skill: instructions only
        meta, _ = front_matter(md.decode('utf-8'))
        conf = json.loads(js.decode('utf-8'))
    except OSError as e: raise SkillError(f'missing {Path(e.filename).name}') from None
    except ValueError: raise SkillError('SKILL.md or palverse.json is not valid UTF-8 / JSON') from None
    if meta.get('name') != sid and not tenant: raise SkillError('SKILL.md name must match the folder name')  # a GitHub skill keeps its own name
    if not meta.get('description'): raise SkillError('SKILL.md needs a description')
    if not isinstance(conf, dict): raise SkillError('palverse.json must be an object')
    d = str(folder.resolve()).replace('\\', '/')
    sub = lambda v: v.replace('{dir}', d) if isinstance(v, str) else v
    lst = lambda k: [sub(x) for x in conf.get(k) or []] if isinstance(conf.get(k) or [], list) else None
    tools, allow, deny, requires, grants, hooks = (lst(k) for k in ('tools', 'allow', 'deny', 'requires', 'grants', 'hooks'))
    if None in (tools, allow, deny, requires, grants, hooks): raise SkillError('list fields must be lists')
    if not set(tools) <= SKILL_TOOLS: raise SkillError(f'tools must be within {sorted(SKILL_TOOLS)}')
    if not all(isinstance(r, str) and bash_rule_ok(r) for r in allow): raise SkillError('allow: only exact Bash(<absolute command>:*) rules')
    if not all(isinstance(p, str) for p in requires): raise SkillError('requires: absolute paths only')
    if not all(bash_rule_ok(r, d, requires) for r in allow): raise SkillError('allow: commands must be in the skill folder or listed in requires')
    if allow and 'Bash' not in tools: raise SkillError('allow rules need the Bash tool')
    if not all(isinstance(r, str) and re.fullmatch(r'(Read|Bash)\(/?/[^()\s]+\)', r) for r in deny): raise SkillError('deny: only Read(//path) rules')
    if not all(isinstance(p, str) and is_abs(p) and '..' not in p for p in requires): raise SkillError('requires: absolute paths only')
    if not set(grants) <= GRANTS: raise SkillError(f'grants must be within {sorted(GRANTS)}')
    if not set(hooks) <= HOOKS: raise SkillError(f'hooks must be within {sorted(HOOKS)}')
    if tenant and (grants or hooks or requires or conf.get('mcp') is not None): raise SkillError(TENANT_RULES)
    mcp = conf.get('mcp')
    if mcp is not None:
        if not isinstance(mcp, dict) or set(mcp) - {'url', 'secret', 'header'}: raise SkillError('mcp: an object with url and an optional secret and header')
        if not isinstance(mcp.get('url'), str) or not MCP_URL_RE.match(mcp['url']): raise SkillError('mcp: url must be a plain https URL')
        if 'secret' in mcp and not (isinstance(mcp['secret'], str) and SECRET_RE.match(mcp['secret'])): raise SkillError('mcp: secret must be a short name')
        if 'header' in mcp and not (isinstance(mcp['header'], str) and HEADER_RE.match(mcp['header']) and mcp.get('secret')): raise SkillError('mcp: header must be a header name, with a secret')
        mcp = {'url': mcp['url'], 'secret': os.path.join(MCP_SECRETS, mcp['secret'] + '.token') if mcp.get('secret') else None,
               'header': mcp.get('header') or 'Authorization'}
    risk = conf.get('risk', 'medium')
    if risk not in RISKS: raise SkillError('risk must be low, medium or high')
    label = str(conf.get('label') or sid)[:40]
    return {'id': tenant_id_of(sid) if tenant else sid, 'name': sid, 'workspace': tenant, 'label': label, 'description': meta['description'][:600], 'summary': str(conf.get('summary') or label)[:120],
            'category': str(conf.get('category') or ('Workspace' if tenant else 'Other'))[:40], 'risk': risk, 'help': str(conf.get('help') or '')[:300],
            'agent_only': tenant or bool(conf.get('agent_only')), 'tools': sorted(set(tools)), 'allow': allow,
            'deny': deny, 'requires': requires, 'grants': sorted(set(grants)), 'hooks': sorted(set(hooks)), 'dir': d, 'mcp': mcp,
            'available': all(os.path.exists(p) for p in requires + ([mcp['secret']] if mcp and mcp['secret'] else [])),
            'version': hashlib.sha256(md + b'\0' + js).hexdigest()[:12]}  # changes when its instructions or policy change


_cache = {}
def load(root=None, tenant=False):
    """{id: skill} for every valid folder, plus {id: error} for the invalid ones. Re-read when the folder changes (a deploy
    replaces files), so new skills need no restart. tenant: a workspace's skills folder (ids ws-<name>)."""
    root = Path(root or SKILLS_DIR)
    if tenant and not root.is_dir(): return {}, {}
    try: entries = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(('.', '_')))
    except OSError: return {}, {}
    stamp = tuple((p.name, max((f.stat().st_mtime_ns for f in (p / 'SKILL.md', p / 'palverse.json') if f.exists()), default=0)) for p in entries)
    key = f'{root}|{tenant}'
    if _cache.get(key, (None,))[0] == stamp: return _cache[key][1], _cache[key][2]
    skills, errors = {}, {}
    for p in entries:
        try: s = load_one(p, tenant); skills[s['id']] = s
        except SkillError as e: errors[tenant_id_of(p.name) if tenant else p.name] = str(e)
    _cache[key] = (stamp, skills, errors)
    return skills, errors


PUB = ('id', 'label', 'description', 'summary', 'category', 'risk', 'help', 'agent_only', 'grants', 'hooks', 'available', 'version')
pub = lambda s: {**{k: s[k] for k in PUB}, 'mcp': bool(s['mcp']), **({'workspace': True, 'name': s['name']} if s.get('workspace') else {}),
                 **({'pack': s['pack']} if s.get('pack') else {})}


def catalog(root=None):
    """What Palverse shows when choosing an agent's permissions and skills (no paths or rules)."""
    skills, errors = load(root)
    return {'permissions': [{'id': k, **{f: v[f] for f in ('label', 'summary', 'risk', 'help')}} for k, v in PERMISSIONS.items()],
            'skills': [pub(s) for s in skills.values()], 'invalid': errors}


def pack_record(tdir, pack):
    try: d = json.loads((Path(tdir) / PACKS / f'{pack}.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return None
    return d if isinstance(d, dict) else None


_pack_cache = {}
def load_packs(tdir):
    """{id: skill} and {id: error} for the skills of every pack of a workspace (each pack's record lists its skill folders)."""
    root = Path(tdir) / PACKS
    try: recs = sorted(p for p in root.iterdir() if p.suffix == '.json' and TENANT_NAME_RE.match(p.stem))
    except OSError: return {}, {}
    skills, errors = {}, {}
    for rec in recs:
        d = pack_record(tdir, rec.stem) or {}
        base = root / rec.stem
        try: stamp = (rec.stat().st_mtime_ns, base.stat().st_mtime_ns)
        except OSError: continue
        key = str(rec)
        if _pack_cache.get(key, (None,))[0] != stamp:
            got, bad = {}, {}
            for name, rel in sorted((d.get('skills') or {}).items()):
                folder = base / rel if isinstance(rel, str) and '..' not in rel.split('/') else None
                try:
                    if folder is None or folder.name != name: raise SkillError('invalid skill folder in the pack')
                    sk = load_one(folder, tenant=True)
                    got[sk['id']] = sk | {'pack': rec.stem, 'root': str(base.resolve()).replace('\\', '/')}
                except SkillError as e: bad[tenant_id_of(name)] = str(e)
            _pack_cache[key] = (stamp, got, bad)
        skills.update(_pack_cache[key][1]); errors.update(_pack_cache[key][2])
    return skills, errors


def load_tenant(tdir):
    """A workspace's skills: its single skills and its packs' skills (a name in both: the single skill, the pack's is listed as invalid)."""
    one, bad = load(tdir, tenant=True)
    packed, pbad = load_packs(tdir)
    clash = {k: 'a single skill of the same name is installed' for k in packed if k in one}
    return {**{k: v for k, v in packed.items() if k not in one}, **one}, {**pbad, **clash, **bad}


def packs(tdir):
    """The workspace's packs: id, source, skills, setup state (no paths)."""
    root = Path(tdir) / PACKS
    out = []
    for rec in sorted(root.glob('*.json')) if root.is_dir() else []:
        d = pack_record(tdir, rec.stem)
        if d: out.append({'id': rec.stem, 'source': d.get('source'), 'skills': sorted(tenant_id_of(n) for n in d.get('skills') or {}),
                          'setup': d.get('setup') or {'state': 'none'}, 'at': d.get('at'), 'setup_candidates': d.get('setup_candidates') or []})
    return out


def tenant_catalog(tdir):
    """A workspace's own skills (no paths or rules): {'skills': [...], 'invalid': {id: error}, 'packs': [...]}."""
    skills, errors = load_tenant(tdir)
    return {'skills': [pub(s) for s in skills.values()], 'invalid': errors, 'packs': packs(tdir)}


def known(ids, root=None):
    """Every id is a permission, role tool, system skill or a well-formed workspace skill id (policy() leaves out one that the
    session's workspace does not have, e.g. removed meanwhile)."""
    skills, _ = load(root)
    return {i for i in ids if not is_tenant_id(i)} <= set(PERMISSIONS) | set(ROLE_TOOLS) | set(skills)


SHELL_CMD_RE = re.compile(r'[a-z0-9][a-z0-9._+-]{0,39}')


def shell_rules(commands):
    """Shell limited to chosen programs (Palverse console, per workspace): each may run with any arguments, nothing else."""
    cmds = sorted({c for c in commands if isinstance(c, str) and SHELL_CMD_RE.fullmatch(c)})
    return [r for c in cmds for r in (f'Bash({c})', f'Bash({c}:*)')]


def host_only(s):
    """A skill a sandboxed session cannot have: it runs programs outside its folder (e.g. remote Chrome's Grid login on the host)
    or its MCP server uses one of our shared secrets (e.g. the Buffer key), which the session could read."""
    return bool(s['requires'] or (s['mcp'] and s['mcp'].get('secret')))


def policy(ids, agent, skill_env=None, root=None, shell_commands=None, sandbox=False, tenant_dir=None):
    """Tools, allow/deny rules, prompt index and environment for a session with these permissions and skills.
    skill_env: values Palverse minted for this turn (PALVERSE_API, PALVERSE_TOKEN_<SCOPE>); only the names that an enabled
    skill's grants call for are passed on. shell_commands: when a list, the shell permission allows only those programs, and
    workspace skills keep their instructions but not their commands (a script would get round that list).
    tenant_dir: the session's workspace skills folder (ws-<name> ids); agents only."""
    skills, _ = load(root)
    if tenant_dir and agent: skills = {**skills, **load_tenant(tenant_dir)[0]}
    names, allow, deny, index, env, mcp, manuals = set(), [], [], [], {}, {}, {}
    scripts = {}
    wanted = set()
    for t in sorted(ids):
        src = PERMISSIONS.get(t) or ROLE_TOOLS.get(t)
        if src:
            names |= set(src['tools'])
            if t == 'shell' and shell_commands is not None:
                allow += [r for r in src['allow'] if r != 'Bash'] + shell_rules(shell_commands)
            else: allow += src['allow']
            continue
        s = skills.get(t)
        if not s or (s['agent_only'] and not agent) or (sandbox and host_only(s)): continue
        own = [] if s['workspace'] and shell_commands is not None else s['allow']  # a limited Shell: a workspace skill only reads
        names |= (set(s['tools']) if own or not s['workspace'] else set()) | {'Read'}
        allow += own + [f"Read(/{posix(s.get('root') or s['dir'])}/**)"]  # a pack's skill reads its whole pack (shared kit/, references)
        if s.get('root'): env.update(PACK_ENV(s['root']))  # what the pack's setup downloaded (browsers, caches)
        deny += s['deny']
        for rule in own:
            match = re.fullmatch(r'Bash\(python3 ([^ ]+\.py):\*\)', rule)
            if match and match[1].startswith(s['dir'] + '/'):
                scripts[t] = match[1]
        if s['mcp']: mcp[s['id']] = s['mcp']; allow.append(f"mcp__{s['id']}")  # the skill id is the MCP server name
        index.append(f"- {s['id']}{' (a workspace skill)' if s['workspace'] else ''}: {s['description']}\n  Instructions: {s['dir']}/SKILL.md ({{dir}} in it means {s['dir']})"
                     + (f"\n  Run its scripts by their full path ({'python3 ' if any('python3 ' in r for r in own) else ''}{s['dir']}/scripts/…), "
                        'never cd into its folder; it is read-only, so write outputs to your workspace.' if s['workspace'] and own else '')
                     + (f"\n  Part of the pack {s['pack']} ({s['root']}): Palverse ran its setup (manage.py skill-setup); never run the pack's setup "
                        'or install scripts yourself. If the skill says something is missing, tell the person it needs skill-setup.' if s.get('pack') else ''))
        manuals[t] = f"{s['dir']}/SKILL.md"  # every enabled skill's manual, also those without a script (e.g. composio: MCP tools)
        for g in s['grants']: wanted |= {'PALVERSE_API', f'PALVERSE_TOKEN_{g.upper()}'}
    for k, v in (skill_env or {}).items():
        if k in wanted and isinstance(v, str) and ENV_VALUE_RE.match(v): env[k] = v
    # tokens only over https, to this host, or to the bundle's own API inside Docker (RA_SKILL_API, docker-compose.prod.yml: http://api)
    inside = os.environ.get('RA_SKILL_API', '').rstrip('/')
    if env.get('PALVERSE_API') and not (re.match(r'^(https://|http://(localhost|127\.0\.0\.1)[:/])', env['PALVERSE_API'])
                                        or (inside and env['PALVERSE_API'].rstrip('/') == inside)): env.pop('PALVERSE_API')
    prompt = ('# Skills\nYou have these skills. Before you use one for the first time in a conversation, Read its SKILL.md and '
              'follow it. Run its commands exactly as written there.\n' + '\n'.join(index)) if index else None
    return {'scripts': scripts, 'manuals': manuals, 'tools': names, 'allow': allow, 'deny': deny, 'prompt': prompt, 'env': env, 'mcp': mcp,
            'hooks': {h for t in ids if t in skills and not (sandbox and host_only(skills[t])) for h in skills[t]['hooks']}}


def install_tenant(src, tdir, name=None):
    """Install (or replace) a workspace skill from a folder of an agent's workspace: copied (regular files only, no links or
    hidden names, size limits), validated before anything is replaced, then swapped in at once, so a running turn never sees half a skill.
    -> the skill's catalog entry. SkillError when the folder is not a valid skill."""
    src, tdir = Path(src), Path(tdir)
    name = name or src.name
    if not TENANT_NAME_RE.match(name or ''): raise SkillError('a skill name is 2-37 lowercase letters, digits and dashes')
    if src.is_symlink() or not src.is_dir(): raise SkillError('no such folder in the workspace')
    have = load_tenant(tdir)
    if tenant_id_of(name) in have[0] and not (tdir / name).is_dir(): raise SkillError(f'the pack {have[0][tenant_id_of(name)]["pack"]} already has a skill {name}: pick another --name')
    if not (tdir / name).is_dir() and len(have[0]) + len(have[1]) >= TENANT_MAX_SKILLS: raise SkillError(f'a workspace can have up to {TENANT_MAX_SKILLS} skills')
    files, total = [], 0
    for dp, dns, fns in os.walk(src, followlinks=False):
        rel = Path(dp).relative_to(src)
        for n in dns + fns:
            if n.startswith('.') or n == '__pycache__': continue
            q = Path(dp) / n
            if q.is_symlink(): raise SkillError(f'{rel / n}: links are not allowed')
        dns[:] = [n for n in dns if not n.startswith('.') and n != '__pycache__']
        for n in fns:
            if n.startswith('.'): continue
            q = Path(dp) / n; st = os.lstat(q)
            if st.st_mode & 0o170000 != 0o100000: raise SkillError(f'{rel / n}: only regular files')
            if st.st_size > TENANT_MAX_FILE: raise SkillError(f'{rel / n}: files can be at most {TENANT_MAX_FILE // 1024 // 1024} MB')
            total += st.st_size; files.append((rel / n, bool(st.st_mode & 0o111)))
            if len(files) > TENANT_MAX_FILES: raise SkillError(f'a skill can have up to {TENANT_MAX_FILES} files')
            if total > TENANT_MAX_BYTES: raise SkillError(f'a skill can be at most {TENANT_MAX_BYTES // 1024 // 1024} MB')
    if not (src / 'SKILL.md').is_file(): raise SkillError('the folder needs a SKILL.md')
    tdir.mkdir(parents=True, exist_ok=True); os.chmod(tdir, 0o755)
    stage = Path(tempfile.mkdtemp(prefix='.stage-', dir=tdir)); os.chmod(stage, 0o755)
    try:
        new = stage / name
        for rel, exe in files:
            out = new / rel; out.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            with open(src / rel, 'rb') as f: data = f.read(TENANT_MAX_FILE + 1)
            out.write_bytes(data); os.chmod(out, 0o755 if exe else 0o644)
        load_one(new, tenant=True)  # refused here, before anything replaces the installed copy
        final = tdir / name
        old = stage / '.old'
        if final.exists(): os.rename(final, old)
        os.rename(new, final)
        _cache.pop(f'{tdir}|True', None)
        got = load(tdir, tenant=True)[0].get(tenant_id_of(name))
        if not got: raise SkillError('the skill could not be loaded after installing it')
        return pub(got) | {'updated': old.is_dir()}
    finally: shutil.rmtree(stage, ignore_errors=True)


def remove_tenant(tdir, name):
    """Delete a workspace skill. -> whether it existed."""
    if not TENANT_NAME_RE.match(name or ''): raise SkillError('unknown skill')
    d = Path(tdir) / name
    if d.is_symlink() or not d.is_dir(): return False
    trash = Path(tempfile.mkdtemp(prefix='.trash-', dir=tdir))
    os.rename(d, trash / name); shutil.rmtree(trash, ignore_errors=True)
    _cache.pop(f'{tdir}|True', None)
    return True


def install_pack(src, tdir, pack, skill_dirs, source=None, replace_single=True):
    """Install (or update) a pack: the folder src (already limited and checked by its downloader) with skill_dirs {name: relative
    folder}. Every skill is validated first; then the pack is swapped in at once, keeping its .cache (what setup downloaded) but
    asking for setup again (an update can change what it needs). Single skills with the same names are replaced by the pack's
    (e.g. one skill of the repo installed alone before, without the files it shares). -> its record + replaced names."""
    src, tdir = Path(src), Path(tdir)
    if not TENANT_NAME_RE.match(pack or ''): raise SkillError('a pack name is 2-37 lowercase letters, digits and dashes')
    if not skill_dirs: raise SkillError('the pack has no skills')
    for name, rel in skill_dirs.items():
        if not TENANT_NAME_RE.match(name): raise SkillError(f'{rel}: skill names are 2-37 lowercase letters, digits and dashes')
        load_one(src / rel, tenant=True)
    singles, _ = load(tdir, tenant=True)
    others, _ = load_packs(tdir)
    taken = sorted(n for n in skill_dirs if (o := others.get(tenant_id_of(n))) and o['pack'] != pack)
    if not pack_record(tdir, pack) and len(packs(tdir)) >= TENANT_MAX_PACKS: raise SkillError(f'a workspace can have up to {TENANT_MAX_PACKS} packs (each can download GBs in its setup)')
    if taken: raise SkillError(f'another pack already has {", ".join(taken)}')
    keep = {k for k, v in others.items() if v['pack'] != pack} | {k for k in singles if k[len(TENANT_PREFIX):] not in skill_dirs or not replace_single}
    if len(keep) + len(skill_dirs) > TENANT_MAX_SKILLS: raise SkillError(f'a workspace can have up to {TENANT_MAX_SKILLS} skills')
    root = tdir / PACKS; root.mkdir(parents=True, exist_ok=True); os.chmod(tdir, 0o755); os.chmod(root, 0o755)
    final, old = root / pack, root / f'.old-{pack}-{os.getpid()}'
    for dp, dns, fns in os.walk(src):
        os.chmod(dp, 0o755)
        for n in fns:
            q = os.path.join(dp, n); os.chmod(q, 0o755 if os.stat(q).st_mode & 0o111 else 0o644)
    if final.exists():
        os.rename(final, old)
        if (old / '.cache').is_dir(): os.rename(old / '.cache', src / '.cache')
    shutil.move(str(src), str(final))
    shutil.rmtree(old, ignore_errors=True)
    replaced = []
    if replace_single:
        for n in skill_dirs:
            if tenant_id_of(n) in singles and remove_tenant(tdir, n): replaced.append(n)
    rec = {'id': pack, 'source': source, 'skills': dict(sorted(skill_dirs.items())), 'at': int(__import__('time').time()),
           'setup': {'state': 'needed'}, 'setup_candidates': setup_candidates(final, skill_dirs)}
    write_pack_record(tdir, pack, rec)
    return rec | {'replaced': replaced}


def write_pack_record(tdir, pack, rec):
    p = Path(tdir) / PACKS / f'{pack}.json'; tmp = p.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(rec, indent=1), encoding='utf-8'); os.chmod(tmp, 0o644); os.replace(tmp, p)


def setup_candidates(base, skill_dirs):
    """Scripts that look like the pack's one-time setup (outside its skill folders): what the agent shows the person."""
    base = Path(base); skill_roots = {Path(r) for r in skill_dirs.values()}
    out = []
    for p in sorted(base.rglob('*')):
        rel = p.relative_to(base)
        if not p.is_file() or len(rel.parts) > 3 or any(x.startswith('.') for x in rel.parts) or 'node_modules' in rel.parts: continue
        if any(r == Path('.') or r in rel.parents for r in skill_roots if r != Path('.')): continue
        if re.fullmatch(r'(setup|install|bootstrap)(\.sh)?', p.name) or p.name in ('requirements.txt', 'package.json'): out.append(rel.as_posix())
    return out[:20]


def remove_pack(tdir, pack):
    """Delete a pack and everything its setup downloaded. -> its skill ids, or None when there is no such pack."""
    if not TENANT_NAME_RE.match(pack or ''): raise SkillError('unknown pack')
    rec = pack_record(tdir, pack)
    if rec is None: return None
    root = Path(tdir) / PACKS
    trash = Path(tempfile.mkdtemp(prefix='.trash-', dir=root))
    if (root / pack).is_dir() and not (root / pack).is_symlink(): os.rename(root / pack, trash / pack)
    (root / f'{pack}.json').unlink(missing_ok=True)
    (root / f'{pack}.setup.log').unlink(missing_ok=True)
    shutil.rmtree(trash, ignore_errors=True)
    return sorted(tenant_id_of(n) for n in rec.get('skills') or {})


def mcp_config(servers):
    """The --mcp-config document for a policy's MCP servers, with each token read from its secret file. A server whose token is
    missing is left out (the skill shows as unavailable), so a session never starts with a half-configured server."""
    out = {}
    for sid, m in sorted(servers.items()):
        conf = {'type': 'http', 'url': m['url']}
        if m['secret']:
            try: token = Path(m['secret']).read_text(encoding='utf-8').strip()
            except OSError: continue
            if not TOKEN_RE.match(token): continue
            conf['headers'] = {m['header']: f'Bearer {token}' if m['header'].lower() == 'authorization' else token}  # e.g. xi-api-key: <key>
        out[sid] = conf
    return {'mcpServers': out} if out else None


if __name__ == '__main__':  # validate a skills folder before deploying: python3 skills.py <skills dir>
    import sys
    found, bad = load(sys.argv[1] if len(sys.argv) > 1 else None)
    for s in found.values():
        print(f"ok       {s['id']:<16} {s['label']} ({s['risk']})" + ('' if s['available'] else f"  [missing on this host: {', '.join(p for p in s['requires'] + [(s['mcp'] or {}).get('secret')] if p and not os.path.exists(p))}]"))
    for k, v in bad.items(): print(f'INVALID  {k:<16} {v}')
    sys.exit(1 if bad or not found else 0)
