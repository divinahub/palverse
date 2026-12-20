"""Calendar events agents add to the workspace calendar (docs/agent-calendar.md). Set 2026-12-15.

An event is a note on the calendar (a launch, a planned post, a deadline): nothing runs. It is all day (dates) or timed (a local
time in a timezone), with up to 5 labels. An agent adds, changes and deletes its own events with the `automations` skill
(/api/agent/automations/calendar, scope automation); it never sees another agent's. Owners and admins see them all in
☰ → Tools → Calendar, next to the automations (automations.calendar), and can delete one there."""
import datetime, re, secrets
import automations as AUT

MAX_PER_AGENT, TITLE_MAX, NOTES_MAX, LABELS_MAX, LABEL_LEN, SPAN_DAYS, LIST_MAX = 1000, 120, 2000, 5, 30, 92, 200
DAY = 86400000
Err = AUT.AutoError


def coll(A): return A.db.agent_calendar_events
async def ensure_indexes(A):
    await coll(A).create_index('id', unique=True)
    await coll(A).create_index([('tenant_id', 1), ('start', 1)])
    await coll(A).create_index([('tenant_id', 1), ('staff', 1), ('start', 1)])


def utc_ms(d): return int(datetime.datetime(d.year, d.month, d.day, tzinfo=datetime.timezone.utc).timestamp() * 1000)


def date(v, what):
    v = str(v or '').strip()
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', v): raise ValueError
        d = datetime.date.fromisoformat(v)
        if not 2000 <= d.year <= 2100: raise ValueError
        return d
    except ValueError: raise Err(f'{what} looks like "2026-12-24", or "2026-12-24 09:00" for a time') from None


def when(o):
    """{start, end?, tz?} as the agent writes them -> the stored times. start/end (ms; end exclusive for all-day events, whose ms
    are UTC midnights) are for searching; the local texts are what the agent sees and edits."""
    s, e, tz = str(o.get('start') or '').strip(), str(o.get('end') or '').strip(), o.get('tz')
    if len(s) <= 10:
        a = date(s, 'start'); b = date(e, 'end of an all-day event') if e else a
        out = {'all_day': True, 'start': utc_ms(a), 'end': utc_ms(b) + DAY, 'start_text': str(a), 'end_text': str(b) if b != a else None, 'tz': None}
    else:
        date(s[:10], 'start')
        if e: date(e[:10], 'end')
        a = AUT.parse_at(s, tz); b = AUT.parse_at(e, tz) if e else a
        out = {'all_day': False, 'start': a, 'end': b, 'start_text': s.replace('T', ' '), 'end_text': e.replace('T', ' ') or None, 'tz': tz}
    if b < a: raise Err('end is before start')
    if out['end'] - out['start'] > SPAN_DAYS * DAY: raise Err(f'an event lasts at most {SPAN_DAYS} days')
    return out


async def labels(A, T, v):
    """Up to 5 short labels, without doubles; one the workspace already uses in another case keeps its spelling."""
    if not isinstance(v, list): raise Err('labels is a list of words')
    used = {x.lower(): x for x in await known_labels(A, T)}; out = {}
    for x in v:
        x = re.sub(r'\s+', ' ', re.sub(r'[\x00-\x1f\x7f,]', ' ', str(x or ''))).strip().lstrip('#').strip()
        if not x: continue
        if len(x) > LABEL_LEN: raise Err(f'a label is at most {LABEL_LEN} characters')
        out.setdefault(x.lower(), used.get(x.lower(), x))
    if len(out) > LABELS_MAX: raise Err(f'an event has at most {LABELS_MAX} labels')
    return list(out.values())


async def known_labels(A, T): return sorted(await coll(A).distinct('labels', {'tenant_id': T}), key=str.lower)


def notes(v):
    v = str(v or '').strip()
    return AUT.clean(v, NOTES_MAX, 'notes') if v else ''


def describe(e):
    return {k: v for k, v in {'id': e['id'], 'title': e['title'], 'start': e['start_text'], 'end': e.get('end_text'), 'tz': e.get('tz'), 'all_day': e['all_day'],
                              'labels': e.get('labels') or [], 'notes': e.get('notes') or '', 'created_by': e.get('by')}.items() if v is not None}


# ---------------------------------------------------------------- the agent's API (skill token, scope automation)
async def api(A, req, p, method, tok):
    """/api/agent/automations/calendar[/<ev_id>] for the agent's own events."""
    T, staff, chat, J = tok['tenant_id'], tok['staff'], tok.get('chat') or {}, A.J
    m = re.fullmatch(r'/api/agent/automations/calendar(?:/(ev_[0-9a-f]{12}))?', p)
    if not m: return J(404, {'error': 'unknown calendar endpoint'})
    mine = {'tenant_id': T, 'staff': staff}
    ev = await coll(A).find_one({**mine, 'id': m[1]}, {'_id': 0}) if m[1] else None
    if m[1] and not ev: return J(404, {'error': 'no event of yours with that id (event-list)'})
    try:
        if method == 'GET' and ev: return J(200, {'event': describe(ev)})
        if method == 'GET':
            q = req.query_params
            a = utc_ms(date(q['from'], 'from')) if q.get('from') else AUT.now_ms() - DAY
            b = utc_ms(date(q['to'], 'to')) + DAY if q.get('to') else None
            found = {**mine, '$or': [{'end': {'$gt': a}}, {'start': {'$gte': a}}], **({'start': {'$lt': b}} if b else {})}
            rows = [describe(e) async for e in coll(A).find(found, {'_id': 0}).sort('start', 1).limit(LIST_MAX + 1)]
            return J(200, {'events': rows[:LIST_MAX], 'more': len(rows) > LIST_MAX, 'labels_in_use': await known_labels(A, T)})
        if method == 'DELETE' and ev:
            await coll(A).delete_one({'id': ev['id'], **mine}); return J(200, {'deleted': ev['id']})
        if (method, bool(ev)) not in (('POST', False), ('PUT', True)): return J(405, {'error': 'method not allowed'})
        o = await A.jbody(req, 20000); o = o if isinstance(o, dict) else {}
        upd = {'updated': AUT.now_ms()}
        if not ev or 'title' in o: upd['title'] = AUT.clean(o.get('title'), TITLE_MAX, 'title')
        if not ev or 'notes' in o: upd['notes'] = notes(o.get('notes'))
        if not ev or 'labels' in o: upd['labels'] = await labels(A, T, o.get('labels') or [])
        if ev and 'start' in o and 'end' not in o and ev.get('end_text'): raise Err('this event has an end: give the new end too (or an empty one to remove it)')
        if not ev or any(k in o for k in ('start', 'end', 'tz')):
            upd.update(when({'start': o.get('start', ev and ev['start_text']), 'end': o.get('end', ev and ev.get('end_text')), 'tz': o.get('tz', ev and ev.get('tz'))}))
        if ev:
            if len(upd) == 1: raise Err('nothing to change')
            await coll(A).update_one({'id': ev['id'], **mine}, {'$set': upd})
            return J(200, {'event': describe({**ev, **upd})})
        if await coll(A).count_documents(mine) >= MAX_PER_AGENT: return J(429, {'error': f'{MAX_PER_AGENT} events is the limit for an agent; delete old ones first'})
        e = {'id': 'ev_' + secrets.token_hex(6), **mine, **upd, 'by': f"{chat.get('by') or 'someone'} · {chat.get('role') or 'chat'}", 'created': AUT.now_ms()}
        await coll(A).insert_one(dict(e))
        return J(201, {'event': describe(e)})
    except Err as x: return J(400, {'error': str(x)})


# ---------------------------------------------------------------- the calendar in Palverse (owner/admin)
async def between(A, T, start, end, limit):
    """-> (events touching start..end, truncated). All-day events are dates, so they are looked up 14 h wider for any viewer's timezone."""
    pad = 14 * 3600000; out = []
    q = {'tenant_id': T, '$or': [{'all_day': False, 'start': {'$lt': end}, 'end': {'$gte': start}}, {'all_day': True, 'start': {'$lt': end + pad}, 'end': {'$gt': start - pad}}]}
    async for e in coll(A).find(q, {'_id': 0}).sort('start', 1).limit(limit + 1):
        out.append({**describe(e), 'staff': e['staff'], 'start_at': e['start'], 'end_at': e['end']})
    return out[:limit], len(out) > limit


async def owner_delete(A, T, eid):
    r = await coll(A).delete_one({'tenant_id': T, 'id': eid})
    return A.J(200, {'deleted': eid}) if r.deleted_count else A.J(404, {'error': 'That event no longer exists.'})
