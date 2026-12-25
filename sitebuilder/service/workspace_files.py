"""An agent's workspace files for its owner (docs/agent-workspace.md): list, download, export as a zip, import a zip.

The agent can write in its folder while we read it, and this service runs as root, so nothing here follows a link: every folder on
the way is opened by descriptor with O_NOFOLLOW (no check-then-open on a path), and only plain files are read. Hidden names are
left out: Palverse removes them before a turn anyway (remote_agents.clean_workspace).
The same functions serve a folder that is not an agent's: Folder(path) means that folder itself (the company brain, docs/agent-brain.md)
rather than <agent>/work/; it has no AGENT.md."""
import os, secrets, shutil, stat, time, zipfile, zlib
from pathlib import Path

LIST_MAX, FOLDERS_MAX, DEPTH_MAX = 2000, 3000, 40
EXPORT_BYTES, EXPORT_FILES = 2 * 1024 ** 3, 50_000
ZIP_MAX, UNZIP_BYTES, UNZIP_FILES = 500 * 1024 ** 2, 1024 ** 3, 20_000
DISK_KEEP = 3 * 1024 ** 3  # an import never fills the host
CHUNK = 256 * 1024
STORED = {'.zip', '.gz', '.7z', '.rar', '.jpg', '.jpeg', '.png', '.webp', '.gif', '.mp4', '.mov', '.webm', '.mp3', '.m4a', '.pdf', '.docx', '.xlsx', '.pptx'}


class WsError(Exception):
    def __init__(self, code, msg): super().__init__(msg); self.code = code


class Folder(os.PathLike):
    """A root that is the folder itself, not an agent folder with work/ in it."""
    def __init__(self, path): self.path = os.fspath(path)
    def __fspath__(self): return self.path
    def __repr__(self): return f'Folder({self.path!r})'


def instructions(agent, ps): return ps == [INSTRUCTIONS] and not isinstance(agent, Folder)


def parts(rel):
    """'notes/a.txt' -> ['notes', 'a.txt']; refuses anything that is not a plain path inside the workspace."""
    if not isinstance(rel, str) or '\0' in rel or '\\' in rel or len(rel) > 2000 or rel.startswith('/'): raise WsError(400, 'Invalid path.')
    ps = [p for p in rel.split('/') if p]
    if len(ps) > DEPTH_MAX or any(p.startswith('.') or len(p.encode()) > 255 for p in ps): raise WsError(400, 'Invalid path.')
    return ps


def open_dir(agent, ps, create=False):
    """A descriptor of work/<ps> (the caller closes it). Never goes through a link, also not when work/ itself was swapped."""
    flags, folder = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, isinstance(agent, Folder)
    try: fd = os.open(agent, flags)
    except OSError: raise WsError(404, 'No notes yet.' if folder else 'This agent has no files yet.')
    for i, p in enumerate(ps if folder else ['work', *ps]):
        try:
            try: new = os.open(p, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create: raise
                os.mkdir(p, 0o755, dir_fd=fd); new = os.open(p, flags, dir_fd=fd); like_parent(new, fd)
        except OSError: raise WsError(404, 'This agent has no files yet.' if i == 0 and not folder else 'Folder not found.')
        finally: os.close(fd)
        fd = new
    return fd


def like_parent(fd, parent):
    """New files belong to whoever owns the folder (root or the sandbox user), so the agent can edit them."""
    s = os.fstat(parent)
    try: os.fchown(fd, s.st_uid, s.st_gid)
    except PermissionError: pass  # not root (tests)


def entries(fd):
    """(name, stat) of the plain files and folders in an open folder, sorted; links, devices and hidden names are skipped."""
    out = []
    with os.scandir(fd) as it:
        for e in it:
            if e.name.startswith('.'): continue
            try: s = e.stat(follow_symlinks=False)
            except OSError: continue
            if stat.S_ISREG(s.st_mode) or stat.S_ISDIR(s.st_mode): out.append((e.name, s))
    return sorted(out, key=lambda x: (not stat.S_ISDIR(x[1].st_mode), x[0].lower(), x[0]))


def walk(fd, prefix='', depth=0):
    """(path, folder descriptor, name, stat) for everything below an open folder, parents first."""
    for name, s in entries(fd):
        yield prefix + name, fd, name, s
        if stat.S_ISDIR(s.st_mode) and depth < DEPTH_MAX:
            try: sub = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except OSError: continue  # removed or swapped meanwhile
            try: yield from walk(sub, f'{prefix}{name}/', depth + 1)
            finally: os.close(sub)


def open_file(fd, name):
    f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)  # O_NONBLOCK: a pipe must not hang us
    s = os.fstat(f)
    if not stat.S_ISREG(s.st_mode): os.close(f); raise OSError('not a file')
    return f, s


def overview(agent, rel=''):
    """One folder's content, plus every folder of the workspace (the tree) and its totals."""
    ps = parts(rel)
    try: root = open_dir(agent, [])
    except WsError:
        if ps: raise
        return {'path': '', 'entries': [], 'more': 0, 'folders': [], 'files': 0, 'bytes': 0}
    folders, n, size = [], 0, 0
    try:
        for p, _, _, s in walk(root):
            if stat.S_ISDIR(s.st_mode):
                if len(folders) < FOLDERS_MAX: folders.append(p)
            else: n += 1; size += s.st_size
    finally: os.close(root)
    fd = open_dir(agent, ps)
    try: es = entries(fd)
    finally: os.close(fd)
    return {'path': '/'.join(ps), 'more': max(0, len(es) - LIST_MAX), 'folders': folders, 'files': n, 'bytes': size,
            'entries': [{'name': name, 'dir': stat.S_ISDIR(s.st_mode), 'mtime': int(s.st_mtime * 1000), **({} if stat.S_ISDIR(s.st_mode) else {'size': s.st_size})}
                        for name, s in es[:LIST_MAX]]}


def read(agent, rel):
    """-> (name, size, iterator of bytes)"""
    ps = parts(rel)
    if not ps: raise WsError(400, 'Choose a file.')
    fd = open_dir(agent, ps[:-1])
    try: f, s = open_file(fd, ps[-1])
    except OSError: raise WsError(404, 'File not found.')
    finally: os.close(fd)
    def stream():
        left = s.st_size  # exactly the announced length, also when the agent is writing to the file
        with os.fdopen(f, 'rb') as h:
            while left > 0 and (b := h.read(min(CHUNK, left))): left -= len(b); yield b
    return ps[-1], s.st_size, stream()


def read_text(agent, rel, limit=1_000_000):
    """A text file of the workspace, or None when it is missing or not a plain file."""
    try: _, _, it = read(agent, rel)
    except WsError: return None
    return b''.join(it)[:limit].decode('utf-8', errors='replace')


def put_bytes(fd, name, chunks):
    """Write a file into an open folder: next to its place, then moved in (a link with that name is replaced, not followed)."""
    tmp = '.import-' + secrets.token_hex(8)
    out = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=fd)
    try:
        with os.fdopen(out, 'wb') as h:
            for b in chunks: h.write(b)
            like_parent(h.fileno(), fd)
        os.rename(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
    except BaseException:
        try: os.unlink(tmp, dir_fd=fd)
        except OSError: pass
        raise


def write_text(agent, rel, text, expect=None):
    """expect: the file's mtime (ms) when it was opened; it changed since (an agent wrote it) -> 409, nothing written."""
    ps = parts(rel)
    if not ps: raise WsError(400, 'Choose a file.')
    fd = open_dir(agent, ps[:-1], create=True)
    try:
        if expect is not None and stamp_in(fd, ps[-1]) not in (None, expect):
            raise WsError(409, 'This file was changed since you opened it. Copy your text, go back and open it again.')
        put_bytes(fd, ps[-1], [text.encode()])
    finally: os.close(fd)


def stamp_in(fd, name):
    try: s = os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError: return None
    return int(s.st_mtime * 1000) if stat.S_ISREG(s.st_mode) else None


def stamp(agent, rel):
    """A file's mtime in ms (what the editor sends back as expect), or None."""
    ps = parts(rel)
    if not ps: return None
    try: fd = open_dir(agent, ps[:-1])
    except WsError: return None
    try: return stamp_in(fd, ps[-1])
    finally: os.close(fd)


TEXT_MAX = 1024 * 1024  # a text file the owner opens in the editor
INSTRUCTIONS = 'AGENT.md'  # the agent's instructions, at the top of its workspace: edited, never renamed or deleted


def text_file(agent, rel):
    """-> (text, size) of a text file the owner can edit; 413 when too large, 415 when it is not text (binary or not UTF-8)."""
    name, size, it = read(agent, rel)
    if size > TEXT_MAX: raise WsError(413, 'This file is too large to edit here (over 1 MB). Download it instead.')
    b = b''.join(it)
    if b'\0' in b[:8192]: raise WsError(415, 'This is not a text file. Download it instead.')
    try: return b.decode('utf-8'), size
    except UnicodeDecodeError: raise WsError(415, 'This is not a text file (not UTF-8). Download it instead.')


def protected(rel): return parts(rel) == [INSTRUCTIONS]  # an agent's AGENT.md (a Folder has none: see instructions())


def rename(agent, rel, new):
    """A file or folder gets a new name in the same folder; never over something that exists, never AGENT.md."""
    ps = parts(rel)
    if not ps: raise WsError(400, 'Choose a file.')
    if not isinstance(new, str) or not new.strip() or '/' in new or new.strip() != new or parts(new) != [new]: raise WsError(400, 'Give it a name without "/" (not starting with a dot).')
    if instructions(agent, ps) or instructions(agent, ps[:-1] + [new]): raise WsError(409, 'AGENT.md holds the agent’s instructions: it keeps its name.')
    fd = open_dir(agent, ps[:-1])
    try:
        try: os.stat(new, dir_fd=fd, follow_symlinks=False); raise WsError(409, f'{new} already exists here.')
        except FileNotFoundError: pass
        try: os.rename(ps[-1], new, src_dir_fd=fd, dst_dir_fd=fd)
        except FileNotFoundError: raise WsError(404, 'File not found.')
    finally: os.close(fd)
    return '/'.join(ps[:-1] + [new])


def delete(agent, rel):
    """Delete one file (never AGENT.md; a link is removed, not followed)."""
    ps = parts(rel)
    if not ps: raise WsError(400, 'Choose a file.')
    if instructions(agent, ps): raise WsError(409, 'AGENT.md holds the agent’s instructions: edit it instead.')
    fd = open_dir(agent, ps[:-1])
    try:
        try: s = os.stat(ps[-1], dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError: raise WsError(404, 'File not found.')
        if stat.S_ISDIR(s.st_mode): raise WsError(400, 'Only files can be deleted here.')
        os.unlink(ps[-1], dir_fd=fd)
    finally: os.close(fd)


class _Sink:
    """Collects what zipfile writes, so the zip goes out while it is made (no temporary file, no long wait)."""
    def __init__(self): self.b = []
    def write(self, d): self.b.append(bytes(d)); return len(d)
    def flush(self): pass
    def take(self): b, self.b = b''.join(self.b), []; return b


def export(agent, rel=''):
    """-> (zip name without .zip, iterator of the zip's bytes) of the workspace or one folder."""
    ps = parts(rel); fd = open_dir(agent, ps); n = size = 0
    try:
        for _, _, _, s in walk(fd):
            if stat.S_ISREG(s.st_mode): n += 1; size += s.st_size
            if n > EXPORT_FILES or size > EXPORT_BYTES: raise WsError(413, f'Too large to export at once (up to {EXPORT_BYTES // 1024 ** 3} GB and {EXPORT_FILES:,} files). Export its folders one by one.')
    except BaseException: os.close(fd); raise
    def stream():
        sink = _Sink()
        try:
            with zipfile.ZipFile(sink, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                for path, at, name, s in walk(fd):
                    info = zipfile.ZipInfo(path, max(time.localtime(s.st_mtime)[:6], (1980, 1, 1, 0, 0, 0)))
                    if stat.S_ISDIR(s.st_mode):
                        info.filename += '/'; info.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10; z.writestr(info, b''); continue
                    try: f, _ = open_file(at, name)
                    except OSError: continue  # removed meanwhile
                    info.external_attr = (stat.S_IFREG | 0o644) << 16
                    info.compress_type = zipfile.ZIP_STORED if os.path.splitext(name)[1].lower() in STORED else zipfile.ZIP_DEFLATED
                    with os.fdopen(f, 'rb') as h, z.open(info, 'w', force_zip64=True) as out:
                        while b := h.read(CHUNK):
                            out.write(b)
                            if d := sink.take(): yield d
                    if d := sink.take(): yield d
            yield sink.take()
        finally: os.close(fd)
    return ps[-1] if ps else '', stream()


def plan(zf):
    """The entries to write: [(path parts, is folder, info)]. A path that leaves the folder refuses the whole zip; links, hidden
    files and macOS extras are left out."""
    out, left_out, total, seen = [], 0, 0, set()
    infos = zf.infolist()
    if len(infos) > UNZIP_FILES: raise WsError(413, f'The zip has too many files (up to {UNZIP_FILES:,}).')
    for i in infos:
        name = i.filename
        ps = [p for p in name.split('/') if p not in ('', '.')]
        if name.startswith('/') or '\\' in name or '\0' in name or '..' in ps: raise WsError(400, 'This zip has unsafe file paths, so nothing was imported.')
        if not ps: continue
        if i.flag_bits & 1: raise WsError(400, 'This zip has a password. Export it without one.')
        mode = i.external_attr >> 16
        if ps[0] == '__MACOSX' or any(p.startswith('.') for p in ps) or (stat.S_IFMT(mode) and not (stat.S_ISREG(mode) or stat.S_ISDIR(mode))): left_out += 1; continue
        if len(ps) > DEPTH_MAX or any(len(p.encode()) > 255 for p in ps): raise WsError(400, 'This zip has file names that are too long.')
        if (key := tuple(ps)) in seen: continue
        seen.add(key); total += i.file_size; out.append((ps, i.is_dir(), i))
    if total > UNZIP_BYTES: raise WsError(413, f'The zip is too large when unpacked (up to {UNZIP_BYTES // 1024 ** 3} GB).')
    return out, left_out, total


def import_zip(agent, rel, zip_path, overwrite):
    """Unpack a zip into work/<rel>. overwrite False keeps files that exist. Files that are not in the zip always stay.
    Each file is written next to its place and moved in, so a broken import never leaves half a file."""
    base = parts(rel)
    try: zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError, ValueError): raise WsError(400, 'That is not a zip file, or it is damaged.')
    with zf:
        todo, left_out, total = plan(zf)
        if not todo: raise WsError(400, 'There is nothing to import in this zip.')
        if shutil.disk_usage(agent).free - total < DISK_KEEP: raise WsError(507, 'The agent host is low on disk space. Try again later.')
        os.close(open_dir(agent, base, create=True))
        added = replaced = kept = written = 0; clash = []
        for ps, is_dir, info in todo:
            try: fd = open_dir(agent, base + (ps if is_dir else ps[:-1]), create=True)
            except WsError: clash.append('/'.join(ps)); continue  # a file is in the way of a folder
            try:
                if is_dir: continue
                name = ps[-1]
                try: old = os.stat(name, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError: old = None
                if old and stat.S_ISDIR(old.st_mode): clash.append('/'.join(ps)); continue
                if old and not overwrite: kept += 1; continue
                def chunks():
                    nonlocal written
                    with zf.open(info) as src:
                        while b := src.read(CHUNK):
                            written += len(b)
                            if written > UNZIP_BYTES: raise WsError(413, 'The zip is too large when unpacked.')
                            yield b
                try: put_bytes(fd, name, chunks())
                except (zipfile.BadZipFile, NotImplementedError, EOFError, zlib.error):
                    raise WsError(400, f'The zip is damaged at {"/".join(ps)[:120]}. Files before it were imported.')
                if old: replaced += 1
                else: added += 1
            finally: os.close(fd)
    return {'added': added, 'replaced': replaced, 'kept': kept, 'left_out': left_out, 'clash': clash[:20], 'clashes': len(clash)}


class Imports:
    """Zips on their way in: uploaded in pieces (the proxies in front cap one request), then unpacked in the background."""
    MAX_AGE, MAX_OPEN = 3600, 4
    def __init__(self, folder): self.dir, self.all = Path(folder), {}; shutil.rmtree(self.dir, ignore_errors=True)

    def sweep(self):
        for k, u in list(self.all.items()):
            if u['status'] != 'unpacking' and time.time() - u['at'] > self.MAX_AGE: self.drop(k)

    def drop(self, k):
        if u := self.all.pop(k, None): u['file'].unlink(missing_ok=True)

    def start(self, key, rel, size, overwrite, by):
        parts(rel); self.sweep()
        if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= ZIP_MAX: raise WsError(413, f'A zip can be up to {ZIP_MAX // 1024 ** 2} MB.')
        for k, u in list(self.all.items()):
            if u['key'] == key:
                if u['status'] == 'unpacking': raise WsError(409, 'An import is already running for this agent.')
                self.drop(k)  # a new one replaces an abandoned or finished one
        if len(self.all) >= self.MAX_OPEN: raise WsError(429, 'Too many imports are running. Try again in a few minutes.')
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        if shutil.disk_usage(self.dir).free - size < DISK_KEEP: raise WsError(507, 'The agent host is low on disk space. Try again later.')
        k = 'wi_' + secrets.token_hex(12)
        self.all[k] = {'key': key, 'path': rel, 'size': size, 'overwrite': bool(overwrite), 'by': by, 'got': 0, 'status': 'uploading', 'at': time.time(),
                       'file': self.dir / f'{k}.zip', 'result': None, 'error': None, 'told': False}
        self.all[k]['file'].touch(mode=0o600); return k

    def get(self, key, k):
        u = self.all.get(k)
        if not u or u['key'] != key: raise WsError(404, 'This import is gone. Start it again.')
        return u

    def add(self, u, offset, data):
        if u['status'] != 'uploading': raise WsError(409, 'This zip is already uploaded.')
        if offset + len(data) == u['got'] and data: return  # a repeated piece (its answer got lost)
        if offset != u['got'] or not data or u['got'] + len(data) > u['size']: raise WsError(409, 'The upload got out of step. Start it again.')
        with open(u['file'], 'ab') as f: f.write(data)
        u['got'] += len(data); u['at'] = time.time()

    def busy(self, key): return any(u['key'] == key and u['status'] == 'unpacking' for u in self.all.values())

    def view(self, u):
        fresh = u['status'] == 'done' and not u['told']; u['told'] = u['told'] or fresh
        return {'status': u['status'], 'got': u['got'], 'size': u['size'], 'path': u['path'], 'result': u['result'], 'error': u['error'], 'fresh': fresh}
