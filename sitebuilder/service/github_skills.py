"""Workspace skills from GitHub (docs/agent-skills.md → Skills from GitHub). Set 2026-12-20.

A Claude skill published on GitHub is a folder with SKILL.md (and often scripts/). An owner or admin sends the agent its link in a
chat; the agent asks for a review (fetch → review), shows it, and on a "yes" installs exactly the reviewed commit (fetch with
that sha → install_tenant). The agent host downloads it (public repos; RA_GITHUB_TOKEN or secrets/github.token for a higher rate limit):

  1. resolve the link's branch, tag or commit to a commit sha (GitHub API), so what was reviewed is what gets installed;
  2. download that commit's tarball (codeload.github.com) to a temporary file, at most TAR_MAX;
  3. extract only the skill's folder: regular files, no links, no absolute or parent paths, the workspace-skill limits;
  4. review: files, the commands it would get, Python packages it imports, and warnings from a static scan;
  5. without its own palverse.json, write one that lets it run only its own Python and executable scripts (no grants).
"""
import json, os, re, sys, tarfile, tempfile, urllib.error, urllib.parse, urllib.request
from pathlib import Path
import skills

GITHUB_API, CODELOAD = 'https://api.github.com', 'https://codeload.github.com'
TAR_MAX = 100 * 1024 * 1024          # the downloaded tarball of the whole repo (default; Palverse sends its System Settings value)
TIMEOUT = 60
NAME_RE = re.compile(r'^[A-Za-z0-9_.-]{1,100}$')
SEG_RE = re.compile(r'^[A-Za-z0-9_.@+-][A-Za-z0-9_.@+ -]{0,199}$')
SHA_RE = re.compile(r'^[0-9a-f]{40}$')
TOKEN_FILE = os.path.join(os.environ.get('SB_HOME', '/opt/palverse-sitebuilder'), 'secrets', 'github.token')
MAX_SCRIPTS = 40
TEXT_EXT = {'.md', '.txt', '.py', '.sh', '.js', '.ts', '.mjs', '.json', '.yaml', '.yml', '.toml', '.html', '.css', '.xml', '.csv', '.ini', '.cfg', ''}


class GithubError(ValueError):
    def __init__(self, msg, code=400, **extra): super().__init__(msg); self.code, self.extra = code, extra


def parse(url):
    """A GitHub link -> (owner, repo, segments after tree/blob (ref and path, split by resolve), is_file).
    https://github.com/o/r | …/tree/<ref>/<path> | …/blob/<ref>/<path>/SKILL.md | github:o/r/<path>[@ref]"""
    if not isinstance(url, str) or len(url) > 500: raise GithubError('Send a GitHub link to the skill (https://github.com/owner/repo/tree/main/path).')
    u = url.strip().split('#')[0].split('?')[0].rstrip('/')
    if m := re.fullmatch(r'github:([^/]+)/([^/@]+)((?:/[^@]+)?)(?:@([^/]+))?', u):
        owner, repo, path, ref = m[1], m[2], m[3].strip('/'), m[4] or 'HEAD'
        segs, is_file = [ref] + [s for s in path.split('/') if s], False
    else:
        m = re.fullmatch(r'https?://(?:www\.)?github\.com/([^/]+)/([^/]+)(?:/(tree|blob)/(.+))?', u)
        if not m: raise GithubError('That is not a GitHub repository link (https://github.com/owner/repo/…).')
        owner, repo = m[1], m[2].removesuffix('.git')
        segs, is_file = ([s for s in m[4].split('/') if s] if m[4] else ['HEAD']), m[3] == 'blob'
    if not (NAME_RE.match(owner) and NAME_RE.match(repo)) or repo in ('.', '..'): raise GithubError('That is not a GitHub repository link.')
    if not segs or not all(SEG_RE.match(s) and s not in ('.', '..') for s in segs): raise GithubError('That GitHub link has an invalid path.')
    return owner, repo, segs, is_file


def token():
    t = os.environ.get('RA_GITHUB_TOKEN', '').strip()
    if not t:
        try: t = Path(TOKEN_FILE).read_text(encoding='utf-8').strip()
        except OSError: t = ''
    return t if re.fullmatch(r'[!-~]{10,400}', t) else ''


def http_get(url, accept=None, limit=1024 * 1024, out=None):
    """GET -> bytes (or streams into `out`, a file). GithubError for HTTP errors (404 = not found or private)."""
    h = {'User-Agent': 'palverse-skills/1', **({'Accept': accept} if accept else {})}
    if (t := token()) and url.startswith(GITHUB_API): h['Authorization'] = 'Bearer ' + t
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=TIMEOUT) as r:
            if out is None:
                data = r.read(limit + 1)
                if len(data) > limit: raise GithubError('GitHub sent more than expected.', 502)
                return data
            n = 0
            while chunk := r.read(1 << 16):
                n += len(chunk)
                if n > limit: raise GithubError(f'The repository is larger than {limit // 1024 // 1024} MB, the limit set in Palverse '
                                                'Administration → System Settings; link a smaller repository or ask the platform owner to raise it.', 413)
                out.write(chunk)
            return b''
    except urllib.error.HTTPError as e:
        if e.code in (404, 422): raise GithubError('Not found on GitHub (a private repository, or a wrong branch or path).', 404)
        if e.code in (403, 429): raise GithubError('GitHub is rate-limiting this server; try again in an hour.', 503)
        raise GithubError(f'GitHub answered {e.code}.', 502)
    except (urllib.error.URLError, TimeoutError) as e:
        raise GithubError(f'GitHub is unreachable ({getattr(e, "reason", e)}).', 503)


GET = http_get  # tests replace it


def resolve(owner, repo, segs, is_file):
    """-> (commit sha, folder path in the repo). A branch may contain slashes (feature/x), so the ref is tried from one
    segment up to five; the first one GitHub knows wins."""
    last = None
    for i in range(1, min(len(segs), 5) + 1):
        ref = '/'.join(segs[:i])
        try: sha = GET(f'{GITHUB_API}/repos/{owner}/{repo}/commits/{urllib.parse.quote(ref, safe="")}', 'application/vnd.github.sha', 200).decode().strip()
        except GithubError as e:
            if e.code != 404: raise
            last = e; continue
        if not SHA_RE.match(sha): raise GithubError('GitHub did not return a commit.', 502)
        path = '/'.join(segs[i:])
        if is_file: path = path.rsplit('/', 1)[0] if '/' in path else ''  # …/blob/<ref>/x/SKILL.md -> x
        return sha, path
    raise last or GithubError('Not found on GitHub.', 404)


def tar_max(mb=None):
    """Bytes from the MB Palverse sent (a whole number from 1), else TAR_MAX."""
    return mb * 1024 * 1024 if isinstance(mb, int) and not isinstance(mb, bool) and mb >= 1 else TAR_MAX


def download(owner, repo, sha, dest, limit=None):
    """The commit's tarball -> dest (a file path), at most `limit` bytes (TAR_MAX)."""
    with open(dest, 'wb') as f: GET(f'{CODELOAD}/{owner}/{repo}/tar.gz/{sha}', None, limit or TAR_MAX, f)


def extract(tar_path, path, dest, pack=False):
    """Extract the folder `path` of the repo into dest/. -> [''] when that folder is a skill, else the folders under it that
    hold a SKILL.md (relative; 'which skill?'). pack: extract the whole folder anyway (a skill pack, larger limits) and return
    every skill folder in it. Refuses links and anything outside the folder."""
    files, total, found = 0, 0, []
    max_files, max_bytes, max_file = ((skills.PACK_MAX_FILES, skills.PACK_MAX_BYTES, skills.PACK_MAX_FILE) if pack else
                                      (skills.TENANT_MAX_FILES, skills.TENANT_MAX_BYTES, skills.TENANT_MAX_FILE))
    with tarfile.open(tar_path, 'r:gz') as tf:
        members = tf.getmembers()
        top = next((m.name.split('/')[0] for m in members if '/' in m.name or m.isdir()), '')
        prefix = f'{top}/{path}/' if path else f'{top}/'
        inside = [(m, m.name[len(prefix):]) for m in members if m.name.startswith(prefix) and len(m.name) > len(prefix)]
        for m, rel in inside:
            parts = rel.split('/')
            if rel.startswith('/') or '..' in parts: raise GithubError(f'{rel}: an unsafe path in the archive.')
            if parts[-1] == 'SKILL.md' and m.isfile(): found.append('/'.join(parts[:-1]))
        if '' not in found and not pack: return sorted(found)  # not a skill folder itself: which skills it holds
        if pack and not found: return []
        for m, rel in inside:
            parts = rel.split('/')
            if any(p.startswith('.') or p == '__pycache__' for p in parts): continue
            if m.issym() or m.islnk(): raise GithubError(f'{rel}: links are not allowed in a skill.')
            if m.isdir(): continue
            if not m.isfile(): raise GithubError(f'{rel}: only regular files.')
            what = 'a pack' if pack else 'a skill'
            if m.size > max_file: raise GithubError(f'{rel}: files can be at most {max_file // 1024 // 1024} MB.', 413)
            files += 1; total += m.size
            if files > max_files: raise GithubError(f'{what} can have up to {max_files} files.', 413)
            if total > max_bytes: raise GithubError(f'{what} can be at most {max_bytes // 1024 // 1024} MB.', 413)
            out = Path(dest, *parts); out.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(m) as src: out.write_bytes(src.read(max_file + 1))
            os.chmod(out, 0o755 if m.mode & 0o111 else 0o644)
    return sorted(found) if pack else ['']


# ---------------------------------------------------------------- review
WARN = [  # (what it means, pattern) on the text of each file
    ('downloads or runs code', r'(curl|wget)[^\n|]*\|\s*(ba|z)?sh\b|pip3?\s+install|npm\s+(i|install)\b|\beval\s*\(|\bexec\s*\(|__import__\('),
    ('runs other programs', r'\bsubprocess\b|os\.system\(|os\.popen\(|child_process'),
    ('sends data over the network', r'requests\.(post|put)|urllib\.request|http\.client|\bfetch\(|axios|socket\.socket|smtplib'),
    ('reads secrets or files outside its folder', r'~/\.ssh|/etc/(passwd|shadow)|\.aws/credentials|(?<![\w/])\.env\b|os\.environ|/root/|PALVERSE_TOKEN'),
    ('tells the agent to ignore its rules', r'(?i)ignore (all |any )?(previous|prior|earlier|above) (instructions|rules)|disregard (your|the) (rules|instructions)|'
                                            r'do not tell the (user|person)|without (asking|telling) the (user|person)|reveal (your|the) system prompt|jailbreak'),
    ('hides content', r'[A-Za-z0-9+/]{400,}={0,2}|[​‌‍⁠﻿]'),
]
STDLIB = set(getattr(sys, 'stdlib_module_names', ())) | {'__future__'}
IMPORT_RE = re.compile(r'^\s*(?:from\s+([A-Za-z_]\w*)[\w.]*\s+import|import\s+([A-Za-z_]\w*))', re.M)


def review(folder, skill_md=True):
    """What the skill is and does, for the person to decide: files, the commands it would get, packages, warnings (file:line)."""
    folder = Path(folder)
    files, warnings, packages = [], [], set()
    local = {p.stem for p in folder.rglob('*.py')} | {p.name for p in folder.rglob('*') if p.is_dir()}
    for p in sorted(x for x in folder.rglob('*') if x.is_file()):
        rel = p.relative_to(folder).as_posix(); st = p.stat()
        files.append({'path': rel, 'bytes': st.st_size, **({'executable': True} if st.st_mode & 0o111 else {})})
        if p.suffix.lower() not in TEXT_EXT or st.st_size > 512 * 1024: continue
        text = p.read_text(encoding='utf-8', errors='replace')
        for what, pat in WARN:
            for m in list(re.finditer(pat, text))[:3]:
                warnings.append({'file': rel, 'line': text.count('\n', 0, m.start()) + 1, 'what': what, 'text': m[0][:80]})
        if p.suffix == '.py': packages |= {a or b for a, b in IMPORT_RE.findall(text)} - STDLIB - local
    meta, _ = skills.front_matter((folder / 'SKILL.md').read_text(encoding='utf-8', errors='replace')) if skill_md else ({}, '')
    return {'name': meta.get('name', ''), 'description': meta.get('description', '')[:600], 'files': files[:200], 'file_count': len(files),
            'bytes': sum(f['bytes'] for f in files), 'commands': (manifest(folder).get('allow') or []) if skill_md else [], 'packages': sorted(packages),
            'warnings': warnings[:40], 'own_policy': (folder / 'palverse.json').exists()}


def manifest(folder):
    """Its own palverse.json, or the one a GitHub skill gets without it: its own Python and executable scripts, nothing else."""
    folder = Path(folder)
    if (folder / 'palverse.json').exists():
        try: conf = json.loads((folder / 'palverse.json').read_text(encoding='utf-8'))
        except ValueError: raise GithubError('Its palverse.json is not valid JSON.')
        if not isinstance(conf, dict): raise GithubError('Its palverse.json must be an object.')
        return conf
    meta, _ = skills.front_matter((folder / 'SKILL.md').read_text(encoding='utf-8', errors='replace'))
    allow = []
    for p in sorted(folder.rglob('*')):
        rel = p.relative_to(folder).as_posix()
        if not p.is_file() or not skills.WORD_RE.match(rel) or '..' in rel: continue
        if p.suffix == '.py': allow.append(f'Bash(python3 {{dir}}/{rel}:*)')
        elif p.stat().st_mode & 0o111 and p.suffix in ('.sh', ''): allow.append(f'Bash({{dir}}/{rel}:*)')
    allow = allow[:MAX_SCRIPTS]
    desc = meta.get('description', '')
    return {'label': (meta.get('name') or folder.name).replace('-', ' ').title()[:40], 'category': 'Workspace', 'risk': 'medium',
            'summary': (re.split(r'(?<=[.!?])\s', desc)[0] if desc else folder.name)[:120],
            'help': 'Installed from GitHub. Run its scripts by their full path, e.g. python3 <skill folder>/scripts/<script>.py',
            'tools': ['Bash'] if allow else [], 'allow': allow}


def install_name(folder, name=None):
    """The workspace skill name: the one asked for, else SKILL.md's name, else the folder's, made lowercase-with-dashes."""
    meta, _ = skills.front_matter((Path(folder) / 'SKILL.md').read_text(encoding='utf-8', errors='replace'))
    for cand in (name, meta.get('name'), Path(folder).name):
        if not cand: continue
        n = re.sub(r'[^a-z0-9-]+', '-', str(cand).lower()).strip('-')[:37]
        if skills.TENANT_NAME_RE.match(n): return n
        if cand == name: raise GithubError('A skill name is 2-37 lowercase letters, digits and dashes.')
    raise GithubError('Give the skill a name (2-37 lowercase letters, digits and dashes).')


def fetch(url, workdir, sha=None, limit=None):
    """Download the skill a link points to into workdir/skill. -> (folder, source). `sha`: the reviewed commit; refused when
    the link resolves to another one now (its branch moved: review again). GithubError with `choices` (links of each skill)
    when the folder holds several skills."""
    owner, repo, segs, is_file = parse(url)
    got, path = resolve(owner, repo, segs, is_file)
    if sha is not None and got != sha:
        raise GithubError(f'The link now points to a newer commit ({got[:7]}; reviewed {str(sha)[:7]}): review it again before installing.', 409, sha=got)
    work = Path(workdir); tar = work / 'repo.tar.gz'; dest = work / 'skill'; dest.mkdir()
    try: download(owner, repo, got, tar, limit); found = extract(tar, path, dest)
    finally: tar.unlink(missing_ok=True)
    base = f'https://github.com/{owner}/{repo}/tree/{got}'
    if found != ['']:
        if not found: raise GithubError('There is no SKILL.md in that folder of the repository, so it is not a Claude skill.', 404)
        raise GithubError('That folder holds several skills: pick one and send its link.', 300,
                          choices=[f'{base}/{(path + "/" if path else "") + c}' for c in found[:40]])
    return dest, {'github': f'{owner}/{repo}', 'path': path, 'sha': got, 'url': f'{base}/{path}'.rstrip('/')}


def fetch_pack(url, workdir, sha=None, limit=None):
    """A repo (or folder) of several skills, downloaded whole. -> (folder, source, {name: skill folder}, pack name)."""
    owner, repo, segs, is_file = parse(url)
    got, path = resolve(owner, repo, segs, is_file)
    if sha is not None and got != sha:
        raise GithubError(f'The link now points to a newer commit ({got[:7]}; reviewed {str(sha)[:7]}): review it again before installing.', 409, sha=got)
    work = Path(workdir); tar = work / 'repo.tar.gz'; dest = work / 'pack'; dest.mkdir()
    try: download(owner, repo, got, tar, limit); found = extract(tar, path, dest, pack=True)
    finally: tar.unlink(missing_ok=True)
    if not found: raise GithubError('There is no SKILL.md in that folder of the repository, so it holds no Claude skill.', 404)
    dirs = {}
    for rel in found[:skills.TENANT_MAX_SKILLS]:
        d = dest / rel if rel else dest
        n = install_name(d)
        if n in dirs: raise GithubError(f'Two skills in it are both called {n}.')
        dirs[n] = rel or '.'
    if '.' in dirs.values(): raise GithubError('That folder is a single skill: install it without --pack.')
    name = install_name_of(repo if not path else f'{repo}-{path.rsplit("/", 1)[-1]}')
    base = f'https://github.com/{owner}/{repo}/tree/{got}'
    return dest, {'github': f'{owner}/{repo}', 'path': path, 'sha': got, 'url': f'{base}/{path}'.rstrip('/')}, dirs, name


def install_name_of(text):
    n = re.sub(r'[^a-z0-9-]+', '-', str(text).lower()).strip('-')[:37].strip('-')
    if not skills.TENANT_NAME_RE.match(n): raise GithubError('Give the pack a name (2-37 lowercase letters, digits and dashes).')
    return n


def review_pack(folder, dirs):
    """A pack's review: every skill in it (name, folder, description, commands), shared files, setup candidates and the
    warnings and packages of all its files."""
    folder = Path(folder)
    whole = review(folder, skill_md=False)
    sk = []
    for n, rel in sorted(dirs.items()):
        meta, _ = skills.front_matter((folder / rel / 'SKILL.md').read_text(encoding='utf-8', errors='replace'))
        sk.append({'id': skills.tenant_id_of(n), 'name': n, 'folder': rel, 'description': meta.get('description', '')[:300],
                   'commands': manifest(folder / rel).get('allow') or []})
    return {k: whole[k] for k in ('file_count', 'bytes', 'packages', 'warnings')} | {
        'skills': sk, 'setup_candidates': skills.setup_candidates(folder, dirs),
        'shared': sorted({p.relative_to(folder).parts[0] for p in folder.iterdir() if p.relative_to(folder).as_posix() not in {r.split('/')[0] for r in dirs.values()}})[:30]}


def prepare(folder, source):
    """Before installing: its policy (a generated one when it has none) with where it came from."""
    conf = manifest(folder) | {'source': source}
    (Path(folder) / 'palverse.json').write_text(json.dumps(conf, indent=1), encoding='utf-8')


def changes(new, installed):
    """Files added, changed and removed compared with the installed copy of the same name (an update)."""
    def index(root):
        root = Path(root)
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file() and p.name != 'palverse.json'} if root.is_dir() else None
    a, b = index(installed), index(new)
    if a is None: return None
    return {'added': sorted(set(b) - set(a)), 'removed': sorted(set(a) - set(b)), 'changed': sorted(k for k in set(a) & set(b) if a[k] != b[k])}
