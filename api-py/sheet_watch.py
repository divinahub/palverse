"""Google Sheet watch on a webhook (docs/agent-webhooks.md → Sheet watch). Set 2026-12-09.

A webhook can watch one Google Sheet (a tab or a range) through the workspace's Google Drive connection (google_drive.py). Every
few minutes Palverse asks Drive whether the file changed (modifiedTime: one cheap call); when it did, it reads the values, compares
them with the copy it kept, and records one event on the webhook listing the changes (cell, old → new; rows added or removed; who
changed the file). The event then goes the usual way: the chosen agent's note, the handler, the log. The first read only keeps the
copy. Runs from the automations scheduler (production API only).
"""
import asyncio, json, re, time

MAX_WATCHES = 10                # sheet watches per workspace
MAX_CELLS = 20_000              # cells compared; a larger range is cut (rows first)
MAX_CHANGES = 200               # changed cells listed in one event
EVERY = (1, 2, 5, 10, 15, 30, 60)
BACKOFF_MIN = 30                # after Google refuses (sign-in expired, no access): try again in 30 minutes
URL_RE = re.compile(r'/spreadsheets/d/([A-Za-z0-9_-]{10,200})')


class WatchError(ValueError):
    def __init__(self, msg, code=400): super().__init__(msg); self.code = code


def now_ms(): return int(time.time() * 1000)
def snaps(A): return A.db.sheet_snapshots


def file_id(v):
    """A spreadsheet URL or its id -> the id."""
    v = str(v or '').strip()
    m = URL_RE.search(v)
    fid = m[1] if m else v
    if not re.fullmatch(r'[A-Za-z0-9_-]{10,200}', fid): raise WatchError("give the Google Sheet's link or id")
    return fid


def col(n):  # 0 -> A, 25 -> Z, 26 -> AA
    s = ''
    n += 1
    while n: n, r = divmod(n - 1, 26); s = chr(65 + r) + s
    return s


def start_of(rng):
    """'Sheet1!C3:F9' -> ('Sheet1', row 2, col 2) zero-based; 'Sheet1' -> ('Sheet1', 0, 0)."""
    tab, cells = (rng.rsplit('!', 1) + [''])[:2] if '!' in rng else (rng, '')
    m = re.match(r'\$?([A-Z]+)\$?(\d+)', (cells.split(':')[0] if cells else '').upper())
    if not m: return tab.strip("'"), 0, 0
    c = 0
    for ch in m[1]: c = c * 26 + (ord(ch) - 64)
    return tab.strip("'"), int(m[2]) - 1, c - 1


def cut(values):
    out, n = [], 0
    for r in values or []:
        if n + len(r) > MAX_CELLS: break
        out.append([str(c) if c is not None else '' for c in r]); n += len(r)
    return out


def diff(old, new, rng):
    """-> {tab, changed: [{cell, old, new}], changed_count, rows_before, rows_after} between two value grids of the same range."""
    tab, r0, c0 = start_of(rng)
    changed, count = [], 0
    for i in range(max(len(old), len(new))):
        a, b = (old[i] if i < len(old) else []), (new[i] if i < len(new) else [])
        for j in range(max(len(a), len(b))):
            x, y = (a[j] if j < len(a) else ''), (b[j] if j < len(b) else '')
            if x != y:
                count += 1
                if len(changed) < MAX_CHANGES: changed.append({'cell': f'{col(c0 + j)}{r0 + i + 1}', 'old': x, 'new': y})
    rows = lambda g: len([r for r in g if any(c != '' for c in r)])
    return {'tab': tab, 'changed': changed, 'changed_count': count, 'rows_before': rows(old), 'rows_after': rows(new)}


def pub(w):
    if not w: return None
    return {k: w.get(k) for k in ('file', 'name', 'url', 'range', 'every_min', 'checked_at', 'changed_at', 'error')}


# ---------------------------------------------------------------- set up (Agent Settings, owner/admin)
async def set_watch(A, h, body, by):
    """PUT /webhooks/<id>/watch {sheet: link or id, range?: 'Sheet1' / 'Sheet1!A1:F200', every_min?}."""
    import google_drive as GD, webhooks as WH
    fid = file_id(body.get('sheet'))
    try: every = int(body.get('every_min') or 2)
    except (TypeError, ValueError): every = 0
    if every not in EVERY: raise WatchError(f'check every {", ".join(map(str, EVERY))} minutes')
    others = await WH.hooks(A).count_documents({'tenant_id': h['tenant_id'], 'watch': {'$ne': None}, 'id': {'$ne': h['id']}})
    if others >= MAX_WATCHES: raise WatchError(f'{MAX_WATCHES} sheet watches is the limit for a workspace', 429)
    try:
        tok = await GD.token(A, h['tenant_id'])
        info = await asyncio.to_thread(GD.sheet_info, tok, fid)
    except GD.DriveError as e: raise WatchError(str(e), 400 if e.code in (404, 409) else e.code) from None
    tabs = [t['title'] for t in info.get('tabs') or []]
    rng = str(body.get('range') or '').strip() or (tabs[0] if tabs else '')
    if not rng: raise WatchError('that spreadsheet has no tab')
    tab = rng.split('!')[0].strip("'")
    if tab not in tabs: raise WatchError(f'no tab “{tab}” in that spreadsheet (tabs: {", ".join(tabs)[:200]})')
    w = {'kind': 'sheet', 'file': fid, 'name': info.get('title'), 'url': info.get('url'), 'range': rng, 'every_min': every,
         'next_at': now_ms(), 'modified': None, 'checked_at': None, 'changed_at': None, 'error': None, 'by': by}
    await snaps(A).delete_many({'hook': h['id']})
    await WH.hooks(A).update_one({'id': h['id']}, {'$set': {'watch': w, 'updated': now_ms()}})
    return w


async def stop_watch(A, h):
    import webhooks as WH
    await WH.hooks(A).update_one({'id': h['id']}, {'$set': {'watch': None, 'updated': now_ms()}})
    await snaps(A).delete_many({'hook': h['id']})


async def find_sheets(A, T, q=''):
    """The workspace's spreadsheets (Drive search) for the picker."""
    import google_drive as GD
    try:
        tok = await GD.token(A, T)
        r = await asyncio.to_thread(GD.list_files, tok, q, '', 'sheet', '', 20)
    except GD.DriveError as e: raise WatchError(str(e), 400 if e.code in (404, 409) else e.code) from None
    return [{'id': f['id'], 'name': f.get('name'), 'modified': f.get('modifiedTime'), 'url': f.get('webViewLink')} for f in r['files']]


# ---------------------------------------------------------------- checking (automations.tick)
async def tick(A):
    import webhooks as WH
    async for h in WH.hooks(A).find({'watch.next_at': {'$lte': now_ms()}, 'enabled': True}).limit(20):
        try: await check(A, h)
        except Exception as e: print('sheet watch', h['id'], type(e).__name__, e, flush=True)


def file_state(tok, fid):
    import google_drive as GD
    return GD.g('GET', f'{GD.DRIVE}/{fid}?fields=modifiedTime,trashed,name,lastModifyingUser(displayName,emailAddress)&supportsAllDrives=true', tok)


async def check(A, h):
    """One check: claim it (move next_at first), ask Drive if the file changed, and if so compare and record an event."""
    import google_drive as GD, webhooks as WH
    w = h['watch']; n = now_ms()
    if not await WH.hooks(A).find_one_and_update({'id': h['id'], 'watch.next_at': w['next_at']},
                                                 {'$set': {'watch.next_at': n + w['every_min'] * 60000, 'watch.checked_at': n}}):
        return  # another worker took it
    if A.BOT_T.get(h['staff']) != h['tenant_id']: return
    try:
        tok = await GD.token(A, h['tenant_id'])
        d = await asyncio.to_thread(file_state, tok, w['file'])
        if d.get('trashed'): raise GD.DriveError(404, 'the spreadsheet is in the Drive trash')
        if w.get('modified') and d.get('modifiedTime') == w['modified']:
            if w.get('error'): await WH.hooks(A).update_one({'id': h['id']}, {'$set': {'watch.error': None}})
            return
        values = cut((await asyncio.to_thread(GD.sheet_get, tok, w['file'], w['range'])).get('values') or [])
    except GD.DriveError as e:
        await WH.hooks(A).update_one({'id': h['id']}, {'$set': {'watch.error': str(e)[:300], 'watch.next_at': n + max(w['every_min'], BACKOFF_MIN) * 60000}})
        return
    old = await snaps(A).find_one({'hook': h['id']})
    await snaps(A).update_one({'hook': h['id']}, {'$set': {'hook': h['id'], 'tenant_id': h['tenant_id'], 'values': values, 'at': n}}, upsert=True)
    upd = {'watch.modified': d.get('modifiedTime'), 'watch.error': None, 'watch.name': d.get('name') or w.get('name')}
    if old is None:  # the first read: only keep the copy
        await WH.hooks(A).update_one({'id': h['id']}, {'$set': upd}); return
    ch = diff(old.get('values') or [], values, w['range'])
    if not ch['changed_count']:  # e.g. formatting, or another tab changed
        await WH.hooks(A).update_one({'id': h['id']}, {'$set': upd}); return
    who = d.get('lastModifyingUser') or {}
    payload = {'source': 'google_sheet', 'spreadsheet': upd['watch.name'], 'url': w.get('url'), 'range': w['range'], 'tab': ch['tab'],
               'changed_count': ch['changed_count'], 'changes': ch['changed'], 'listed': len(ch['changed']),
               'rows_before': ch['rows_before'], 'rows_after': ch['rows_after'],
               'changed_by': {'name': who.get('displayName'), 'email': who.get('emailAddress')} if who else None, 'modified': d.get('modifiedTime')}
    upd['watch.changed_at'] = n
    await WH.hooks(A).update_one({'id': h['id']}, {'$set': upd})
    raw = json.dumps(payload, ensure_ascii=False).encode()
    await WH.record(A, await WH.hooks(A).find_one({'id': h['id']}), raw, 'SHEET', {'content-type': 'application/json', 'user-agent': 'Palverse sheet watch'})
