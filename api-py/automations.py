"""Agent automations: scheduled tasks an agent sets up for itself (docs/agent-automations.md).

An automation is a prompt the agent runs on a schedule (5-field cron, or once at a time) in the chat it was created from, as if
that chat had sent it; the agent's reply goes to that chat. The agent manages its own automations through the `automations`
skill (a per-turn token, scope automation); only an owner or admin talking to it may create, change or delete one.
The scheduler runs in the production API only (PV_WORKERS), so a local copy on the same database never fires twice."""
import asyncio, datetime, re, secrets, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_PER_AGENT, MIN_GAP_MIN, PROMPT_MAX, NAME_MAX, RUNS_KEPT = 20, 15, 2000, 80, 30
TICK_S, BUSY_RETRY_MIN, FAIL_DISABLE = 30, 5, 5
CAL_DAYS, CAL_MAX = 45, 10000  # the calendar: longest range, and planned times / runs in one answer
FIELDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))  # minute hour day-of-month month day-of-week (0 = Sunday; 7 also Sunday)
NAMES = {3: ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 4: ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat']}


class AutoError(ValueError): pass


def now_ms(): return int(time.time() * 1000)
def coll(A): return A.db.agent_automations
def runs(A): return A.db.agent_automation_runs  # run history: id, auto, tenant_id, staff, trigger, by, started, finished, status, detail


# ---------------------------------------------------------------- schedules
def parse_cron(expr):
    """5-field cron -> (sets, dom_any, dow_any). Numbers, names (jan, mon), *, a-b, lists and /steps."""
    parts = str(expr or '').lower().split()
    if len(parts) != 5: raise AutoError('cron needs 5 fields: minute hour day-of-month month day-of-week, e.g. "0 9 * * 1-5"')
    sets = []
    for i, (part, (lo, hi)) in enumerate(zip(parts, FIELDS)):
        vals = set()
        for item in part.split(','):
            m = re.fullmatch(r'(\*|[a-z0-9]+(?:-[a-z0-9]+)?)(?:/(\d+))?', item)
            if not m: raise AutoError(f'cannot read "{item}" in the cron')
            rng, step = m[1], int(m[2] or 1)
            def num(x):
                if x.isdigit(): v = int(x)
                elif i in NAMES and x[:3] in NAMES[i]: v = NAMES[i].index(x[:3]) + (1 if i == 3 else 0)
                else: raise AutoError(f'cannot read "{x}" in the cron')
                if i == 4 and v == 7: v = 0
                if not lo <= v <= hi: raise AutoError(f'{x} is out of range ({lo}-{hi}) in the cron')
                return v
            if rng == '*': a, b = lo, hi
            elif '-' in rng: a, b = num(rng.split('-')[0]), num(rng.split('-')[1])
            else: a = num(rng); b = hi if m[2] else a
            if step < 1 or a > b: raise AutoError(f'cannot read "{item}" in the cron')
            vals |= set(range(a, b + 1, step))
        sets.append(vals)
    return sets, parts[2] == '*', parts[4] == '*'


def zone(tz):
    try: return ZoneInfo(str(tz or ''))
    except (ZoneInfoNotFoundError, ValueError): raise AutoError(f'unknown timezone "{tz}" (use an IANA name like Asia/Ho_Chi_Minh)') from None


def next_cron(expr, tz, after_ms):
    """The first time strictly after after_ms (epoch ms) that the cron matches, in the timezone; None within a year.
    Day rule as in cron: when both day-of-month and day-of-week are restricted, either one matching is enough."""
    (mins, hours, doms, months, dows), dom_any, dow_any = parse_cron(expr)
    z = zone(tz)
    t = datetime.datetime.fromtimestamp(after_ms / 1000, z).replace(second=0, microsecond=0, tzinfo=None) + datetime.timedelta(minutes=1)
    end = t + datetime.timedelta(days=366)
    while t < end:
        dow = (t.weekday() + 1) % 7
        day_ok = (t.day in doms or dow in dows) if not (dom_any or dow_any) else (t.day in doms and dow in dows)
        if t.month not in months or not day_ok:
            t = (t + datetime.timedelta(days=1)).replace(hour=0, minute=0); continue
        if t.hour not in hours:
            t = (t + datetime.timedelta(hours=1)).replace(minute=0); continue
        if t.minute in mins:
            ms = int(t.replace(tzinfo=z).timestamp() * 1000)
            if ms > after_ms: return ms
        t += datetime.timedelta(minutes=1)
    return None


def occurrences(expr, tz, after_ms, to_ms, limit):
    """Every time after after_ms and before to_ms that the cron matches (the same times next_cron steps through), at most limit."""
    (mins, hours, doms, months, dows), dom_any, dow_any = parse_cron(expr)
    z, out = zone(tz), set()
    day = datetime.datetime.fromtimestamp(after_ms / 1000, z).date()
    last = datetime.datetime.fromtimestamp(to_ms / 1000, z).date()
    while day <= last and len(out) < limit:
        dow = (day.weekday() + 1) % 7
        day_ok = (day.day in doms or dow in dows) if not (dom_any or dow_any) else (day.day in doms and dow in dows)
        if day.month in months and day_ok:
            for h in hours:
                for m in mins:
                    ms = int(datetime.datetime(day.year, day.month, day.day, h, m, tzinfo=z).timestamp() * 1000)
                    if after_ms < ms < to_ms: out.add(ms)
        day += datetime.timedelta(days=1)
    return sorted(out)[:limit]


def parse_at(at, tz):
    """'2026-12-24 09:00' (or ISO with T) in the timezone -> epoch ms."""
    m = re.fullmatch(r'(\d{4}-\d{2}-\d{2})[ T](\d{1,2}):(\d{2})', str(at or '').strip())
    if not m: raise AutoError('at looks like "2026-12-24 09:00" (local time in the timezone)')
    try: t = datetime.datetime.fromisoformat(f'{m[1]} {int(m[2]):02d}:{m[3]}').replace(tzinfo=zone(tz))
    except ValueError: raise AutoError('that date or time does not exist') from None
    return int(t.timestamp() * 1000)


def schedule(o, now=None):
    """Validate {cron | at, tz} -> (fields to store, next_at)."""
    now = now or now_ms(); tz = o.get('tz')
    zone(tz)
    if bool(o.get('cron')) == bool(o.get('at')): raise AutoError('give either cron (repeating) or at (once)')
    if o.get('at'):
        at = parse_at(o['at'], tz)
        if at <= now + 30000: raise AutoError('that time has already passed')
        return {'cron': None, 'at': str(o['at']).strip(), 'tz': tz}, at
    first = next_cron(o['cron'], tz, now)
    if first is None: raise AutoError('that cron never runs in the next year')
    second = next_cron(o['cron'], tz, first); third = next_cron(o['cron'], tz, second) if second else None
    gaps = [b - a for a, b in ((first, second), (second, third)) if a and b]
    if gaps and min(gaps) < MIN_GAP_MIN * 60000: raise AutoError(f'automations run at most every {MIN_GAP_MIN} minutes')
    return {'cron': ' '.join(str(o['cron']).split()), 'at': None, 'tz': tz}, first


def iso(ms, tz):
    if not ms: return None
    try: return datetime.datetime.fromtimestamp(ms / 1000, ZoneInfo(tz)).strftime('%Y-%m-%d %H:%M %Z')
    except Exception: return None


def describe(a):
    when = f"on each event of webhook {a.get('hook_name') or a.get('hook')}" if a.get('trigger') == 'webhook' else a.get('cron') or f"once at {a.get('at')}"
    return {'id': a['id'], 'name': a['name'], 'prompt': a['prompt'], 'schedule': when, 'trigger': a.get('trigger') or 'schedule', 'webhook': a.get('hook'), 'tz': a['tz'],
            'enabled': a['enabled'], 'next_run': iso(a.get('next_at'), a['tz']) if a['enabled'] else None, 'last_run': iso(a.get('last_at'), a['tz']),
            'last_status': a.get('last_status'), 'runs': a.get('runs', 0), 'created_by': a.get('by')}


def clean(v, n, what):
    v = re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', str(v or '')).strip()
    if not v: raise AutoError(f'{what} is required')
    if len(v) > n: raise AutoError(f'{what} is too long (at most {n} characters)')
    return v


# ---------------------------------------------------------------- the agent's API (skill token, scope automation)
async def api(A, req, p, method, tok):
    """/api/agent/automations[/<id>[/run]] for the agent's own automations. tok: the skill token record (tenant_id, staff, chat)."""
    T, staff, chat = tok['tenant_id'], tok['staff'], tok.get('chat') or {}
    J = A.J
    if re.match(r'/api/agent/automations/calendar(/|$)', p):  # its events on the workspace calendar
        import agent_calendar as CAL
        return await CAL.api(A, req, p, method, tok)
    m = re.fullmatch(r'/api/agent/automations(?:/(au_[0-9a-f]{12}))?(/run)?', p)
    if not m or (m[2] and not m[1]): return J(404, {'error': 'unknown automations endpoint'})
    aid, run = m[1], m[2]
    if method == 'GET' and not aid:
        return J(200, {'automations': [describe(a) async for a in coll(A).find({'tenant_id': T, 'staff': staff}, {'_id': 0}).sort('created', 1)],
                       'limit': MAX_PER_AGENT, 'min_minutes': MIN_GAP_MIN})
    a = await coll(A).find_one({'tenant_id': T, 'staff': staff, 'id': aid}, {'_id': 0}) if aid else None
    if aid and not a: return J(404, {'error': 'no automation with that id (list them first)'})
    if method == 'GET' and not run: return J(200, {'automation': describe(a)})
    if chat.get('role') not in ('owner', 'admin'):
        return J(403, {'error': 'only the workspace owner or an admin can set up, change, run or delete automations; tell the person to ask them'})
    o = await A.jbody(req, 20000) if method in ('POST', 'PUT') else {}
    o = o if isinstance(o, dict) else {}
    try:
        if method == 'POST' and not aid:
            if not chat.get('wid') or not chat.get('chat_id'): return J(400, {'error': 'automations report to a chat; set them up from a chat with the person'})
            if await coll(A).count_documents({'tenant_id': T, 'staff': staff}) >= MAX_PER_AGENT:
                return J(429, {'error': f'{MAX_PER_AGENT} automations is the limit for an agent; delete one first'})
            name, prompt = clean(o.get('name'), NAME_MAX, 'name'), clean(o.get('prompt'), PROMPT_MAX, 'prompt')
            if o.get('webhook'):  # triggered by each event of one of this agent's webhooks instead of a schedule (webhooks.py)
                import webhooks as WH
                h = await WH.hooks(A).find_one({'tenant_id': T, 'id': str(o['webhook'])})  # any webhook of the workspace: this agent handles it
                if not h: return J(404, {'error': 'no webhook with that id (webhook-list)'})
                if h.get('automation') and await coll(A).find_one({'id': h['automation']}):
                    return J(409, {'error': f'that webhook already has a handler ({h["automation"]}); edit it or delete it first'})
                sched, nxt = {'trigger': 'webhook', 'hook': h['id'], 'hook_name': h['name'], 'cron': None, 'at': None, 'tz': o.get('tz') or 'UTC'}, None
                zone(sched['tz'])
            else: sched, nxt = schedule(o)
            a = {'id': 'au_' + secrets.token_hex(6), 'tenant_id': T, 'staff': staff, 'wid': chat['wid'], 'chat_id': str(chat['chat_id']),
                 'name': name, 'prompt': prompt, **sched, 'enabled': True, 'next_at': nxt, 'runs': 0, 'fails': 0,
                 'by': f"{chat.get('by') or 'someone'} · {chat['role']}", 'created': now_ms(), 'updated': now_ms()}
            await coll(A).insert_one(dict(a))
            if a.get('hook'): await WH.hooks(A).update_one({'id': a['hook']}, {'$set': {'automation': a['id']}})
            return J(201, {'automation': describe(a)})
        if method == 'PUT' and not run:
            return J(200, {'automation': describe(await edit(A, a, o))})
        if method == 'DELETE' and not run:
            await delete(A, a); return J(200, {'deleted': a['id']})
        if method == 'POST' and run:
            await coll(A).update_one({'id': a['id']}, {'$set': {'run_now': True, 'run_kind': 'manual', 'run_by': f"{chat.get('by') or 'someone'} via the agent", 'updated': now_ms()}})
            return J(200, {'queued': a['id'], 'note': 'it runs within a minute, once your current reply is done'})
    except AutoError as e: return J(400, {'error': str(e)})
    return J(405, {'error': 'method not allowed'})


async def edit(A, a, o):
    """Change name, prompt, schedule ({cron | at, tz}) and/or enabled; -> the updated automation. Used by the agent and Agent Settings."""
    upd = {'updated': now_ms()}
    if 'name' in o: upd['name'] = clean(o['name'], NAME_MAX, 'name')
    if 'prompt' in o: upd['prompt'] = clean(o['prompt'], PROMPT_MAX, 'prompt')
    if a.get('trigger') == 'webhook':  # no schedule: only its name, prompt and on/off change
        if any(o.get(k) for k in ('cron', 'at')): raise AutoError('a webhook handler has no schedule; add a separate scheduled automation instead')
        if 'enabled' in o: upd.update(enabled=o['enabled'] is True, fails=0)
        await coll(A).update_one({'id': a['id']}, {'$set': upd})
        return await coll(A).find_one({'id': a['id']}, {'_id': 0})
    if any(k in o for k in ('cron', 'at', 'tz')):
        merged = {'tz': o.get('tz', a['tz']), 'cron': o.get('cron', None if o.get('at') else a.get('cron')),
                  'at': o.get('at', None if o.get('cron') else a.get('at'))}
        sched, nxt = schedule(merged); upd.update(sched, next_at=nxt)
    if 'enabled' in o:
        upd['enabled'] = o['enabled'] is True
        if upd['enabled'] and 'next_at' not in upd:  # resume from now, never replay missed runs
            upd['next_at'] = next_cron(a['cron'], a['tz'], now_ms()) if a.get('cron') else parse_at(a['at'], a['tz'])
            if not upd['next_at'] or upd['next_at'] <= now_ms(): raise AutoError('that one-time automation has passed; give it a new at')
        upd['fails'] = 0
    elif 'next_at' in upd and not a['enabled']: upd['enabled'] = True  # a new schedule switches it back on
    await coll(A).update_one({'id': a['id']}, {'$set': upd})
    return await coll(A).find_one({'id': a['id']}, {'_id': 0})


async def delete(A, a):
    await coll(A).delete_one({'id': a['id']}); await runs(A).delete_many({'auto': a['id']})
    if a.get('hook'):  # the webhook stays (its URL and events), without a handler
        import webhooks as WH
        await WH.hooks(A).update_one({'id': a['hook'], 'automation': a['id']}, {'$set': {'automation': None}})


# ---------------------------------------------------------------- scheduler
async def ensure_indexes(A):
    import agent_calendar as CAL
    await CAL.ensure_indexes(A)
    await runs(A).create_index([('auto', 1), ('started', -1)])
    await runs(A).create_index([('tenant_id', 1), ('staff', 1), ('started', -1)])
    await coll(A).create_index('id', unique=True)
    await coll(A).create_index([('tenant_id', 1), ('staff', 1)])
    await coll(A).create_index([('enabled', 1), ('next_at', 1)])


async def watch(A):
    """Every TICK_S: start the automations that are due, and those asked to run now (production API only)."""
    while True:
        await tick(A)
        await asyncio.sleep(TICK_S)


async def tick(A):
    try:
        due = coll(A).find({'$or': [{'enabled': True, 'next_at': {'$lte': now_ms()}}, {'run_now': True}]}, {'_id': 0}).sort('next_at', 1).limit(20)
        async for a in due: await fire(A, a)
    except Exception as e: print('automations', type(e).__name__, e, flush=True)
    try:
        import webhooks as WH
        await WH.tick(A)  # queued webhook events start their handler automations
    except Exception as e: print('webhook events', type(e).__name__, e, flush=True)
    try:
        import sheet_watch as SWT
        await SWT.tick(A)  # sheet watches due: did the Google Sheet change? (an event on the webhook when it did)
    except Exception as e: print('sheet watch', type(e).__name__, e, flush=True)


async def fire(A, a):
    """Claim one due automation (move next_at first, so it runs once), then start the agent's turn in its chat."""
    import staff_wiring as SW
    n, manual = now_ms(), a.get('run_now') is True
    if manual: claim_q, claim = {'id': a['id'], 'run_now': True}, {'$set': {'last_at': n}, '$unset': {'run_now': '', 'run_by': '', 'run_kind': ''}}
    else:
        nxt = next_cron(a['cron'], a['tz'], n) if a.get('cron') else None
        claim_q, claim = {'id': a['id'], 'next_at': a['next_at'], 'enabled': True}, {'$set': {'next_at': nxt, 'last_at': n, **({} if nxt else {'enabled': False})}}
    if not await coll(A).find_one_and_update(claim_q, claim): return  # another worker took it
    trigger = (a.get('run_kind') or 'manual') if manual else 'scheduled'
    rec = {'id': 'ar_' + secrets.token_hex(6), 'auto': a['id'], 'name': a['name'], 'tenant_id': a['tenant_id'], 'staff': a['staff'],
           'trigger': trigger, 'by': a.get('run_by') if manual else None, 'started': n, 'finished': None, 'status': 'running', 'detail': ''}
    await runs(A).insert_one(dict(rec))
    async for old in runs(A).find({'auto': a['id']}, {'_id': 0, 'id': 1}).sort('started', -1).skip(RUNS_KEPT): await runs(A).delete_one({'id': old['id']})
    async def status(s, ok=True, run_status=None):
        if run_status: await runs(A).update_one({'id': rec['id']}, {'$set': {'status': run_status, 'finished': now_ms(), 'detail': s}})
        d = await coll(A).find_one_and_update({'id': a['id']}, {'$set': {'last_status': s, **({'fails': 0} if ok else {})}, '$inc': {'runs' if ok else 'fails': 1}},
                                              return_document=True)
        if d and not ok and d.get('fails', 0) >= FAIL_DISABLE and d.get('enabled'):
            await coll(A).update_one({'id': a['id']}, {'$set': {'enabled': False, 'last_status': f'{s} (paused after {FAIL_DISABLE} failed runs in a row)'}})
    wire = await SW.W(A).find_one({'id': a['wid'], 'tenant_id': a['tenant_id']})
    conv = await SW.C(A).find_one({'wid': a['wid'], 'chat_id': a['chat_id']})
    wire = SW.chat_wire(wire, a['chat_id']) if wire else None  # an automation set up in the in-app chat reports there
    if not wire or wire.get('staff') != a['staff'] or not conv or not SW.channel_of(wire):
        await runs(A).update_one({'id': rec['id']}, {'$set': {'status': 'skipped', 'finished': now_ms(), 'detail': 'its chat is no longer linked'}})
        await coll(A).update_one({'id': a['id']}, {'$set': {'enabled': False, 'last_status': 'paused: its chat is no longer linked'}}); return
    if not wire.get('enabled', True): return await status('skipped: the agent is paused in Palverse', False, 'skipped')
    key = (wire['id'], a['chat_id'])
    busy = (key in SW.RUNS and not SW.RUNS[key].done()) or (conv.get('busy') and n - (conv.get('last_at') or 0) < (SW.RUN_TIMEOUT + 120) * 1000)
    if busy:  # the agent is working in that chat: try again in a few minutes
        retry = {'run_now': True, 'run_kind': trigger, 'run_by': rec['by']} if manual else {'next_at': n + BUSY_RETRY_MIN * 60000, 'enabled': True}
        await runs(A).update_one({'id': rec['id']}, {'$set': {'status': 'skipped', 'finished': now_ms(), 'detail': f'the agent was busy in that chat; retrying in {BUSY_RETRY_MIN} min' if not manual else 'the agent was busy; retrying shortly'}})
        await coll(A).update_one({'id': a['id']}, {'$set': {**retry, 'last_status': 'waiting: the agent was busy in that chat'}}); return
    wire = await SW.resolve_brain(A, wire)
    br = SW.BRAINS.get((wire.get('brain') or {}).get('type'))
    if not br: return await status('skipped: the agent has no brain', False, 'failed')
    ch = SW.channel_of(wire)
    msg = SW.Inbound(a['chat_id'], a['prompt'], conv.get('user') or {}, conv.get('title') or '', 'private')
    ctx = await SW.context(A, wire, conv, msg)
    ctx['role'] = 'automation'  # not the owner: an automation's turn cannot set up automations or change AGENT.md
    ctx['what'] = f'Automation “{a["name"]}”'  # named in a failure and on the agent host's list of running work
    ctx['text'] = ctx.get('notes', '') + (f'[Automation “{a["name"]}” ({a["id"]}) · {"run now" if manual else "scheduled run"}; set up by {a.get("by")}] {a["prompt"]}\n'
                   '(This is a scheduled task, not a new message. Do it and report the result here; keep it short.)')
    async def run():
        await SW.work(A, wire, ch, br, ctx)
        ok, detail = (ctx.get('outcome') or ('failed', 'no result'))
        await status(('done' if ok == 'done' else 'failed: ' + detail[:200]), ok == 'done', 'done' if ok == 'done' else 'failed')
        await runs(A).update_one({'id': rec['id']}, {'$set': {'detail': (detail or '')[:400]}})
    await coll(A).update_one({'id': a['id']}, {'$set': {'last_status': 'running'}})
    SW.RUN_CTX[key] = ctx
    SW.RUNS[key] = asyncio.create_task(run())


def run_pub(r):
    return {k: r.get(k) for k in ('id', 'trigger', 'by', 'started', 'finished', 'status', 'detail')}


async def owner_api(A, sub, method, body, T, staff, email):
    """Palverse settings (owner/admin): /automations (list with recent runs), /automations/<id> (PUT enabled; PUT name/prompt/cron|at/tz: edit; DELETE),
    /automations/<id>/run (run now; a failed run's re-run)."""
    J = A.J
    m = re.fullmatch(r'/automations(?:/(au_[0-9a-f]{12}))?(/run)?', sub)
    if not m or (m[2] and not m[1]): return J(404, {'error': 'Unknown automations request.'})
    if method == 'GET' and not m[1]:
        out = []
        async for a in coll(A).find({'tenant_id': T, 'staff': staff}, {'_id': 0}).sort('created', 1):
            hist = [run_pub(r) async for r in runs(A).find({'auto': a['id']}, {'_id': 0}).sort('started', -1).limit(RUNS_KEPT)]
            out.append({**describe(a), 'cron': a.get('cron'), 'at': a.get('at'), 'next_at': a.get('next_at') if a['enabled'] else None, 'last_at': a.get('last_at'), 'queued': bool(a.get('run_now')), 'history': hist})
        return J(200, {'automations': out})
    a = await coll(A).find_one({'tenant_id': T, 'staff': staff, 'id': m[1]}, {'_id': 0}) if m[1] else None
    if not a: return J(404, {'error': 'That automation no longer exists.'})
    if m[2] and method == 'POST':
        kind = 'rerun' if body.get('rerun') else 'manual'
        await coll(A).update_one({'id': a['id']}, {'$set': {'run_now': True, 'run_kind': kind, 'run_by': email, 'updated': now_ms()}})
        return J(200, {'queued': a['id']})
    if method == 'PUT' and 'enabled' in body:
        on = body['enabled'] is True; upd = {'enabled': on, 'updated': now_ms()}
        if on and a.get('trigger') == 'webhook': upd['fails'] = 0  # no schedule to restart
        elif on:
            upd['next_at'] = next_cron(a['cron'], a['tz'], now_ms()) if a.get('cron') else parse_at(a['at'], a['tz'])
            if not upd['next_at'] or upd['next_at'] <= now_ms(): return J(400, {'error': 'That one-time automation has passed; ask the agent to give it a new time.'})
            upd['fails'] = 0
        await coll(A).update_one({'id': a['id']}, {'$set': upd}); return J(200, {'ok': True})
    if method == 'PUT':  # Edit: name, instruction and schedule
        o = {k: body[k] for k in ('name', 'prompt', 'cron', 'at', 'tz') if k in body}
        if not o: return J(400, {'error': 'Nothing to change.'})
        if 'cron' in o and not o['cron']: o.pop('cron')
        if 'at' in o and not o['at']: o.pop('at')
        try: return J(200, {'automation': describe(await edit(A, a, o))})
        except AutoError as e: return J(400, {'error': str(e)[:1].upper() + str(e)[1:] + '.'})
    if method == 'DELETE':
        await delete(A, a); return J(200, {'deleted': a['id']})
    return J(405, {'error': 'Not allowed.'})


async def calendar(A, T, agents, start, end):
    """☰ → Tools → Calendar (owner/admin): every agent's automations between two times (epoch ms, at most CAL_DAYS apart).
    Each has its planned times (next_at and what follows it; none while paused or run by a webhook) and the runs already started.
    Also the events agents added (agent_calendar.py) and every label in use.
    agents: {staff: {name, color}} of the workspace."""
    try: start, end = int(start), int(end)
    except (TypeError, ValueError): return A.J(400, {'error': 'Choose the dates to show.'})
    if not 0 < start < end < 32503680000000 or end - start > CAL_DAYS * 86400000: return A.J(400, {'error': f'The calendar shows at most {CAL_DAYS} days at a time.'})
    left, out, cut = CAL_MAX, {}, False
    async for a in coll(A).find({'tenant_id': T}, {'_id': 0}).sort('created', 1):
        times, nxt = [], a.get('next_at') if a['enabled'] else None
        if nxt and nxt < end:
            if nxt >= start: times.append(nxt)
            if a.get('cron'): times += occurrences(a['cron'], a['tz'], max(nxt, start - 1), end, left + 1)
        if len(times) > left: times, cut = times[:left], True
        left -= len(times)
        d = describe(a)
        out[a['id']] = {**{k: d[k] for k in ('id', 'name', 'prompt', 'schedule', 'trigger', 'tz', 'enabled', 'last_status')}, 'staff': a['staff'], 'times': times, 'runs': []}
    seen = 0
    async for r in runs(A).find({'tenant_id': T, 'started': {'$gte': start, '$lt': end}}, {'_id': 0}).sort('started', -1).limit(CAL_MAX):
        seen += 1
        if r['auto'] in out: out[r['auto']]['runs'].append({**run_pub(r), 'detail': (r.get('detail') or '')[:200]})
    import agent_calendar as CAL
    events, more = await CAL.between(A, T, start, end, CAL_MAX)
    return A.J(200, {'automations': list(out.values()), 'events': events, 'labels': await CAL.known_labels(A, T), 'truncated': cut or more or seen >= CAL_MAX,
                     'agents': [{'staff': s, **v} for s, v in agents.items()]})


async def owner_list(A, T, staff):
    return [describe(a) async for a in coll(A).find({'tenant_id': T, 'staff': staff}, {'_id': 0}).sort('created', 1)]
