"""Agents create and manage the workspace's Issues (docs/agent-issues.md). Set 2026-12-16.

The always-on `issues` skill (`issue.py`, scope `issues`) reaches /api/agent/issues with the turn's skill token. Issues are the
same rows people see in the Missions panel (Mongo `issues`); `raised_by`, `assignee` and history `by` hold agent ids.

- Any agent of the workspace may list, read, create and comment on issues, and assign or reassign any issue that is still
  active (not closed, rejected or released).
- Only the issue's owner (the agent or person who raised it) and its assignee may change its status or edit it. An agent
  working for a workspace owner or admin in its chat (chat role owner/admin) acts for them, so it may too.
- Approving or rejecting a proposed issue is a person's decision: only in a turn for an owner or admin. An issue an agent
  creates there starts approved; anywhere else it is proposed and waits for approval in the panel.
"""
import asyncio, re
from pymongo import ReturnDocument

TITLE_MAX, DESC_MAX, NOTE_MAX, LIST_MAX, HIST_MAX = 160, 4000, 1000, 100, 30
ISSUE_IMG_MAX, ISSUE_FILE_MAX = 10, 10  # attachments kept on the issue itself (each add or comment: at most 3 of each, app.take_images / take_files)
BIG = 42 * 1024 * 1024  # request size with attachments (app.IMG_BODY)
ACTIVE = ('proposed', 'approved', 'open', 'done')
FINAL = ('closed', 'rejected', 'released')
AGENT_ST = ('approved', 'rejected', 'open', 'done', 'closed')  # statuses an agent may set ('released' belongs to versions)
# to -> statuses it may come from; reopening (to open from done/closed/rejected) needs a note
FROM = {'approved': ('proposed',), 'rejected': ('proposed', 'approved', 'open'), 'open': ('approved', 'done', 'closed', 'rejected'),
        'done': ('approved', 'open'), 'closed': ('proposed', 'approved', 'open', 'done', 'rejected')}


class IssueError(Exception):
    def __init__(self, code, msg): super().__init__(msg); self.code = code


def clean(v, n): return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', str(v if v is not None else '')).strip()[:n]


def team(A, T): return [b['id'] for b in A.BOTS if A.BOT_T.get(b['id']) == T]
def bot(A, s): return next((x for x in A.BOTS if x['id'] == s), None) or {}
def person(A, s): b = bot(A, s); return (b.get('staffList') or [{}])[0].get('name') or b.get('name') or s
def job(A, s): return bot(A, s).get('name') or ''


def agent(A, T, me, who):
    """An agent of this workspace by id, name (Max) or job (Marketing), or 'me'."""
    w = str(who or '').strip().lstrip('@').lower()
    if not w: raise IssueError(400, 'say which agent (issue.py agents lists them)')
    if w == 'me': return me
    ids = team(A, T)
    for match in (lambda s: s.lower() == w, lambda s: person(A, s).lower() == w, lambda s: job(A, s).lower() == w):
        hit = [s for s in ids if match(s)]
        if len(hit) == 1: return hit[0]
        if len(hit) > 1: raise IssueError(400, f'"{who}" matches several agents ({", ".join(hit)}): use the id')
    raise IssueError(404, f'no agent "{who}" in this workspace (issue.py agents lists them)')


def for_person(chat): return (chat or {}).get('role') in ('owner', 'admin')


def may_change(d, me, chat):
    """The issue's owner (who raised it), its assignee, or a turn for a workspace owner/admin."""
    return me in (d.get('raised_by'), d.get('assignee')) or for_person(chat)


def asked(chat):
    by = clean((chat or {}).get('by'), 60)
    return f' (asked by {by})' if by and (chat or {}).get('role') not in ('automation', 'colleague') else ''


def brief(A, d):
    return {'id': d['id'], 'type': d.get('type'), 'priority': d.get('priority'), 'status': d.get('status'), 'title': d.get('title'),
            'raised_by': d.get('raised_by'), 'assignee': d.get('assignee'), 'assignee_name': person(A, d['assignee']) if d.get('assignee') else None,
            'target_version': d.get('target_version'), 'updated': d.get('updated')}


def full(A, me, chat, d):
    h = d.get('history') or []
    return {**brief(A, d), 'description': d.get('description') or '',
            'history': [{k: x.get(k) for k in ('ts', 'by', 'kind', 'from', 'to', 'text', 'assignee') if x.get(k) not in (None, '')} |
                        ({'attachments': len(x.get('images') or []) + len(x.get('files') or [])} if x.get('images') or x.get('files') else {}) for x in h[-HIST_MAX:]],
            'history_omitted': max(0, len(h) - HIST_MAX),
            'attachments': attachments(d),
            'you_may_change_status': may_change(d, me, chat)}


def attachments(d):
    """Every image and text file of the issue (on the issue, then in comments), for issue.py download."""
    out = []
    for where, src in [('issue', d)] + [(f'comment {x.get("ts")}', x) for x in d.get('history') or [] if x.get('images') or x.get('files')]:
        for k in ('images', 'files'):
            for a in src.get(k) or []:
                out.append({'id': a.get('id'), 'name': a.get('name'), 'kind': 'image' if k == 'images' else 'file', 'size': a.get('size'),
                            **({'width': a['w'], 'height': a['h']} if a.get('w') else {}), 'on': 'issue' if where == 'issue' else 'comment'})
    return out


async def attach(A, T, o, issue_id):
    """The images and text files sent with a create, edit or comment, stored (app.take_images / take_files). -> (images, files)."""
    if not o.get('images') and not o.get('files'): return [], []
    ims, err = await A.take_images(o, T, issue_id)
    if err: raise IssueError(400, err)
    fls, err = await A.take_files(o, T, issue_id)
    if err: raise IssueError(400, err)
    return ims or [], fls or []


async def download(A, T, d, fid):
    """GET /<id>/attachments/<file id>: the bytes of one of this issue's images (WebP) or text files."""
    meta = next((a for a in attachments(d) if a['id'] == fid), None) if re.fullmatch(r'[0-9a-f]{32}', fid or '') else None
    f = meta and await A.GFS_FILES.find_one({'filename': fid, 'metadata.tenant_id': T})
    if not f: raise IssueError(404, 'no such attachment on this issue (issue.py show lists them)')
    try: data = await (await A.GFS.open_download_stream(f['_id'])).read()
    except FileNotFoundError: raise IssueError(404, f'the bytes of {meta["name"] or fid} are missing on this server: ask the person to attach it again')
    ct = 'image/webp' if meta['kind'] == 'image' else 'text/plain; charset=utf-8'
    return A.send(200, data, {'content-type': ct, 'x-content-type-options': 'nosniff', 'cache-control': 'private, no-store',
                              'content-disposition': 'attachment; filename="' + re.sub(r'[^\w .()+-]', '_', meta['name'] or fid) + ('.webp"' if meta['kind'] == 'image' and not str(meta['name']).endswith('.webp') else '"')})


async def body(A, req, lim=40000):
    o = await A.jbody(req, lim)
    return o if isinstance(o, dict) else {}


async def log(A, T, d, me, entry, s=None, feed=None, skip=()):
    """Record one change in the issue's history (and $set s), post it to the live feed, return the issue as stored."""
    n = A.now_ms()
    gone = {'$unset': {'approval': ''}} if d.get('approval') and (s or {}).get('status') not in (None, 'done') else {}  # answered: no longer awaiting approval
    await A.ISS.update_one({'id': d['id'], 'tenant_id': T}, {'$set': {**(s or {}), 'updated': n}, '$push': {'history': {'ts': n, 'by': me, **entry}}, **gone})
    if feed: await A.iss_event(me, *feed, T)  # also tells open panels to reload issues
    else: A.broadcast('issues', {'ts': n}, T)
    after = await A.ISS.find_one({'id': d['id'], 'tenant_id': T}, {'_id': 0})
    spawn(A, T, d, after, me, entry.get('text') if entry.get('kind') == 'status' else '', skip)
    return after


# ---------------------------------------------------------------- telling the owner and the assignee (set 2026-12-16)
def spawn(A, T, before, after, actor, note='', skip=()):
    """Tell the issue's owner and assignee (and a previous assignee) about a new assignee or a new status, in the background:
    a slow or broken chat never holds up the change. Used by the agents' API and by app.issues_api (panel, bot keys)."""
    if not after or not before: return
    if before.get('assignee') == after.get('assignee') and before.get('status') == after.get('status'): return
    async def run():
        try: await changed(A, T, before, after, actor, note, skip)
        except Exception as e: print('issue notify', after.get('id'), type(e).__name__, e, flush=True)
    t = asyncio.get_running_loop().create_task(run())
    PENDING.add(t); t.add_done_callback(PENDING.discard)
PENDING = set()  # running notifications (kept so they are not garbage-collected; tests wait for them)


def who_name(A, T, x):
    if not x: return 'someone'
    if A.BOT_T.get(x) == T: return person(A, x)
    return 'the Palverse owner' if x == 'captain' else 'master' if x == 'master' else str(x).split('@')[0]


def message(A, T, before, after, actor, note, by=None):
    i, title = after['id'], after.get('title') or ''
    lines, by = [], by or who_name(A, T, actor)
    if before.get('assignee') != after.get('assignee'):
        was = before.get('assignee')
        lines.append(f'📌 Mission #{i} “{title}” is now assigned to {who_name(A, T, after.get("assignee")) if after.get("assignee") else "nobody"}'
                     + (f' (was {who_name(A, T, was)})' if was else '') + f', by {by}.')
    if before.get('status') != after.get('status'):
        lines.append(f'🔄 Mission #{i} “{title}”: {before.get("status")} → {after.get("status")}, by {by}.' if not lines
                     else f'Status: {before.get("status")} → {after.get("status")}.')
    if note: lines.append(f'Note: {clean(note, 300)}')
    lines.append(f'{after.get("type") or "mission"} · {after.get("priority") or "med"} priority · now {after.get("status")}'
                 + (f' · assignee {who_name(A, T, after["assignee"])}' if after.get('assignee') else ''))
    return '\n'.join(lines)


async def changed(A, T, before, after, actor, note='', skip=()):
    """Post one message about the change to each person concerned, except whoever made it."""
    to = []
    for x in (after.get('raised_by'), after.get('assignee'), before.get('assignee') if before.get('assignee') != after.get('assignee') else None):
        if x and x != actor and x not in to and x not in skip: to.append(x)
    if not to: return []
    text = message(A, T, before, after, actor, note, await display_name(A, T, actor))
    sent = []
    for x in to:
        role = 'assignee' if x == after.get('assignee') else 'owner' if x == after.get('raised_by') else 'previous assignee'
        where = await agent_where(A, T, x) if A.BOT_T.get(x) == T else await person_where(A, T, x)
        if not where: continue
        wire, ch, chat_id = where
        if role == 'assignee' and A.BOT_T.get(x) == T and actionable(before, after):  # Execute / Reject for an owner or admin of that chat
            name = person(A, x)
            await send_buttons(A, wire, ch, chat_id, f'{text}\n\n▶️ Execute: {name} works on it now, here, with its brain. ✖️ Reject: the mission is '
                                                      'rejected. ✅ Close: the mission is closed (nothing to do). Its owner is told either way.', keyboard(after['id']))
        elif role == 'owner' and after.get('status') == 'done' and before.get('status') != 'done':  # the owner reviews: Close or Re-open
            await send_buttons(A, wire, ch, chat_id, f'{text}\n\n✅ Close: it is finished. 🔁 Re-open: send it back to '
                                                      f'{who_name(A, T, after.get("assignee")) if after.get("assignee") else "work"} with your feedback.', review_keyboard(after['id']))
        else: await ch.send(A, wire, chat_id, text)
        if A.BOT_T.get(x) == T:  # the agent did not write it: keep it in the chat log and give it to the agent with its next message
            hint = f'{text}\n(Palverse posted this: you are the {role} of issue #{after["id"]}; details: issue.py show {after["id"]})'
            await keep_note(A, wire, chat_id, hint)
        sent.append(x)
    return sent


def keyboard(i):
    return {'inline_keyboard': [[{'text': '▶️ Execute', 'callback_data': f'iss:{i}:ok'}, {'text': '✖️ Reject', 'callback_data': f'iss:{i}:no'},
                                 {'text': '✅ Close', 'callback_data': f'iss:{i}:close'}]]}


def actionable(before, after):
    """The assignee gets Execute / Reject / Close when it was just given an issue that may be worked on, when one it has was just
    approved, or when one it finished was reopened."""
    if after.get('status') not in ('approved', 'open'): return False
    return (before.get('assignee') != after.get('assignee') or (before.get('status') == 'proposed' and after.get('status') == 'approved')
            or (before.get('status') in ('done', 'closed', 'rejected') and after.get('status') == 'open'))


def review_keyboard(i):
    return {'inline_keyboard': [[{'text': '✅ Close', 'callback_data': f'iss:{i}:shut'}, {'text': '🔁 Re-open', 'callback_data': f'iss:{i}:reopen'}]]}


async def send_buttons(A, wire, ch, chat_id, text, kb):
    """A Telegram message with buttons; other channels get the text only."""
    import staff_wiring as SW
    if SW.is_app_chat(chat_id): return await SW.APP.send(A, SW.app_wire(wire), chat_id, text)  # the in-app chat: text only
    if (wire.get('channel') or {}).get('type') != 'telegram_bot': return await ch.send(A, wire, chat_id, text)
    await asyncio.to_thread(SW.tg_call, SW.CHANNELS['telegram_bot'].token(A, wire), 'sendMessage',
                            {'chat_id': chat_id, 'text': text[:SW.TG_MAX], 'disable_web_page_preview': True, 'reply_markup': kb})


# ---------------------------------------------------------------- Execute / Reject / Close, tapped in the assignee's chat
EXEC_HOLD = 30 * 60000  # ms: a second Execute within this time (the first still running) does nothing
DONE_TAIL = 1000


async def tap(A, wire, i, decision, who, chat_id, user_id=None, email=None):
    """staff_wiring.tap has checked that an owner or admin who linked this chat tapped. -> the line added under the message.
    ok / no / close: the assignee's Execute / Reject / Close; shut / reopen: the owner's review of a done issue (user_id: who tapped,
    whose next message here is the reason for reopening; email: who they are, for the history)."""
    T, me = wire['tenant_id'], wire['staff']; name = person(A, me)
    d = await A.ISS.find_one({'id': i, 'tenant_id': T}, {'_id': 0})
    if not d: return f'Mission #{i} no longer exists.'
    if decision in ('shut', 'reopen', 'yes'): return await review(A, wire, d, decision, who, str(chat_id), user_id, email)
    if d.get('assignee') != me: return f'Mission #{i} is now assigned to {who_name(A, T, d.get("assignee")) if d.get("assignee") else "nobody"}: nothing done here.'
    if decision in ('no', 'close'):
        to = 'rejected' if decision == 'no' else 'closed'
        if d['status'] in FINAL: return f'Mission #{i} is already {d["status"]}.'
        if d['status'] not in FROM[to]: return f'Mission #{i} is {d["status"]}; it cannot be {to} from here.'
        s = {'status': to, **({'closed_by': me, 'closed_at': A.now_ms()} if to == 'closed' else {})}
        await log(A, T, d, me, {'kind': 'status', 'from': d['status'], 'to': to, 'text': f'{to} by {who} in {name}\'s chat'}, s,
                  ('message', f'{to.capitalize()} #{i}: {d["title"]}'))
        return f'{"✖️ Rejected" if to == "rejected" else "✅ Closed"} by {who}. Mission #{i} is {to}' + ('; its owner is told.' if d.get('raised_by') not in (me, None) else '.')
    if d['status'] not in ('approved', 'open'): return f'Mission #{i} is {d["status"]}; only approved or open missions can be executed.'
    if (d.get('exec_until') or 0) > A.now_ms(): return f'{name} is already working on #{i}.'
    import staff_wiring as SW  # Execute always asks first: the person's own instructions and ideas for the brain (the next message)
    await SW.C(A).update_one({'wid': wire['id'], 'chat_id': str(chat_id)}, {'$set': {'iss_exec': {'id': i, 'user': str(user_id or ''), 'who': who, 'email': email, 'at': A.now_ms()}}})
    return (f'▶️ {who}, reply here with your instructions for {name} on #{i}: what you want, how, your own ideas, what to avoid. '
            f'{name} starts as soon as you send them. Send “cancel” to not start.')


async def start(A, wire, chat_id, d, who, email, instructions):
    """Claim the issue (one run at a time), open it, and start the assignee's turn with the person's instructions. -> what to say."""
    T, me, i, n = wire['tenant_id'], wire['staff'], d['id'], A.now_ms(); name = person(A, me)
    got = await A.ISS.find_one_and_update({'id': i, 'tenant_id': T, 'assignee': me, '$or': [{'exec_until': {'$exists': False}}, {'exec_until': {'$lt': n}}]},
                                          {'$set': {'exec_until': n + EXEC_HOLD, 'exec_by': me}})
    if not got: return f'{name} is already working on #{i}.'
    by, note = reviewer(A, email, me), f'Execute by {who}. Instructions: {instructions}'
    if d['status'] == 'approved':
        d = await log(A, T, d, by, {'kind': 'status', 'from': 'approved', 'to': 'open', 'text': note}, {'status': 'open'},
                      ('task_started', f'Working on #{i}: {d["title"]}'), skip=(me,))
    else: d = await log(A, T, d, by, {'kind': 'comment', 'text': note})
    t = asyncio.get_running_loop().create_task(execute(A, wire, str(chat_id), d, who, instructions)); PENDING.add(t); t.add_done_callback(PENDING.discard)
    return f'▶️ Got it. {name} is working on #{i} here with your instructions…'


def reviewer(A, email, staff):
    """The history's 'by' for a person's review in a chat: as the panel writes it (app.actor_of), else the chat's agent."""
    if not email: return staff
    return 'captain' if email == getattr(A, 'OWNER_EMAIL', None) else email


REOPEN_WAIT = 30 * 60000  # ms the chat waits for the reason after 🔁 Re-open


async def review(A, wire, d, decision, who, chat_id, user_id, email):
    import staff_wiring as SW
    T, i = wire['tenant_id'], d['id']
    if d['status'] != 'done': return f'Mission #{i} is {d["status"]} now: nothing to review.'
    by = reviewer(A, email, wire['staff'])
    if decision == 'yes':  # ✅ Approve on finished work that waits for a yes: it goes on
        await log(A, T, d, by, {'kind': 'status', 'from': 'done', 'to': 'open', 'text': f'Approved by {who} in Telegram: go ahead.', 'person': True},
                  {'status': 'open'}, ('message', f'Approved #{i}: {d["title"]}'), skip=(d.get('raised_by'),))
        return f'✅ Approved by {who}. ' + (f'{who_name(A, T, d["assignee"])} carries on with mission #{i}.' if d.get('assignee') else f'Mission #{i} is open again.')
    if decision == 'shut':
        await log(A, T, d, by, {'kind': 'status', 'from': 'done', 'to': 'closed', 'text': f'closed by {who} (reviewed in Telegram)', 'person': True},
                  {'status': 'closed', 'closed_by': by, 'closed_at': A.now_ms()}, ('message', f'Closed #{i}: {d["title"]}'), skip=(d.get('raised_by'),))
        return f'✅ Closed by {who}. Mission #{i} is finished' + ('; its assignee is told.' if d.get('assignee') else '.')
    await SW.C(A).update_one({'wid': wire['id'], 'chat_id': chat_id}, {'$set': {'iss_reopen': {'id': i, 'user': str(user_id or ''), 'who': who, 'email': email, 'at': A.now_ms()}}})
    return (f'🔁 {who}, reply here with why #{i} should be reopened: what is wrong or missing. '
            f'It goes to {who_name(A, T, d.get("assignee")) if d.get("assignee") else "the assignee"} as feedback. Send “cancel” to leave it done.')


CANCEL = ('cancel', 'stop', 'no', 'huỷ', 'hủy')


async def chat_reply(A, wire, conv, msg):
    """staff_wiring.inbound: a message that answers ▶️ Execute (instructions) or 🔁 Re-open (the reason). None: a normal message."""
    if conv.get('iss_exec'):
        r = await exec_reply(A, wire, conv, msg)
        if r: return r
    return await reopen_reply(A, wire, conv, msg) if conv.get('iss_reopen') else None


async def exec_reply(A, wire, conv, msg):
    """The message after ▶️ Execute, from the person who tapped: their instructions. Required: nothing starts without them."""
    import staff_wiring as SW
    p = conv.get('iss_exec') or {}
    if not p or str((msg.user or {}).get('id') or '') != p.get('user'): return None
    if A.now_ms() - (p.get('at') or 0) > REOPEN_WAIT:
        await SW.C(A).update_one({'_id': conv['_id']}, {'$unset': {'iss_exec': ''}}); return None  # too late: this is just a message
    i, how = p['id'], clean(msg.text, DESC_MAX)
    if how.lower() in CANCEL:
        await SW.C(A).update_one({'_id': conv['_id']}, {'$unset': {'iss_exec': ''}}); return f'OK, {person(A, wire["staff"])} does not start #{i}.'
    if len(how) < 10: return f'Please write a little more for #{i}: what you want, how, your ideas (or “cancel”).'  # still waiting
    await SW.C(A).update_one({'_id': conv['_id']}, {'$unset': {'iss_exec': ''}})
    d = await A.ISS.find_one({'id': i, 'tenant_id': wire['tenant_id']}, {'_id': 0})
    if not d: return f'Mission #{i} no longer exists.'
    if d.get('assignee') != wire['staff']: return f'Mission #{i} is now assigned to {who_name(A, wire["tenant_id"], d.get("assignee")) if d.get("assignee") else "nobody"}: not started.'
    if d['status'] not in ('approved', 'open'): return f'Mission #{i} is {d["status"]} now: not started.'
    return await start(A, wire, conv['chat_id'], d, p.get('who') or 'someone', p.get('email'), how)


async def reopen_reply(A, wire, conv, msg):
    """The message after 🔁 Re-open, from the person who tapped: the reason. -> what to say, or None (not that person: a normal message)."""
    import staff_wiring as SW
    p = conv.get('iss_reopen') or {}
    if not p or str((msg.user or {}).get('id') or '') != p.get('user'): return None
    await SW.C(A).update_one({'_id': conv['_id']}, {'$unset': {'iss_reopen': ''}})
    if A.now_ms() - (p.get('at') or 0) > REOPEN_WAIT: return None  # too late: this is just a message
    T, i, why = wire['tenant_id'], p['id'], clean(msg.text, NOTE_MAX)
    if why.lower() in CANCEL: return f'OK, mission #{i} stays done.'
    if len(why) < 3: return f'Mission #{i} stays done: tap 🔁 Re-open again and write what is wrong or missing.'
    d = await A.ISS.find_one({'id': i, 'tenant_id': T}, {'_id': 0})
    if not d or d['status'] != 'done': return f'Mission #{i} is {d["status"] if d else "gone"} now: not reopened.'
    by = reviewer(A, p.get('email'), wire['staff'])
    await log(A, T, d, by, {'kind': 'status', 'from': 'done', 'to': 'open', 'text': f'Feedback from {p.get("who") or "the owner"}: {why}', 'person': True},
              {'status': 'open'}, ('message', f'Reopened #{i}: {why[:150]}'), skip=(d.get('raised_by'),))
    return (f'🔁 Mission #{i} is open again with your feedback. '
            + (f'{who_name(A, T, d["assignee"])} is told and can be started with ▶️ Execute in its chat.' if d.get('assignee') else 'Assign it to an agent to work on it.'))


def brief_text(d):
    h = [x for x in d.get('history') or [] if x.get('text') and (x.get('kind') == 'comment' or (x.get('kind') == 'status' and x.get('to') == 'open' and x.get('from') in ('done', 'closed', 'rejected')))][-5:]
    lead = ''
    return (lead + f'Issue #{d["id"]}: {d.get("title")}\nType: {d.get("type")} · priority {d.get("priority")} · raised by {d.get("raised_by")}\n'
            f'Description:\n{(d.get("description") or "(none)")[:DESC_MAX]}'
            + ('\nLatest comments:\n' + '\n'.join(f'- {x.get("by")}: {x["text"][:500]}' for x in h) if h else '')
            + ('\nAttachments (read them with issue.py show): ' + ', '.join(x.get('name') or '' for x in (d.get('images') or []) + (d.get('files') or [])) if d.get('images') or d.get('files') else ''))


async def execute(A, wire, chat_id, d, who, instructions='', opener=None, tail=None):
    """The assignee's turn in this chat with its brain, as the person who tapped (the chat's owner or admin); afterwards the issue
    is done (the agent sets it) or keeps the agent's report as a comment. opener / tail: the first line and the closing steps,
    for a turn Palverse starts by itself."""
    import staff_wiring as SW
    T, me, i = wire['tenant_id'], wire['staff'], d['id']
    mine = {'id': i, 'tenant_id': T, 'exec_by': {'$in': [me, None]}}  # release only this run's claim, not a newer assignee's
    if tail is None:
        tail = (f'When it is finished, run `issue.py status {i} done --note "<what you did, with the paths of the files you made>"` '
                f'(add `--needs-approval "<question>"` when the next step needs {who}\'s yes: publishing, sending, scheduling, spending); if you cannot finish, '
                f'`issue.py comment {i} "<what is done and what is left>"`. End with a short report (links, figures, what is still open).')
    try:
        text = ((opener or f'[Palverse: {who} tapped Execute on issue #{i}, assigned to you. Do it now.]') + f'\n{brief_text(d)}\n\n'
                + (f'{who}\'s instructions and ideas for this run (follow them; they come before your own ideas):\n<<<\n{instructions}\n>>>\n\n' if instructions else '') +
                f'Do it as if {who} had asked you in this chat, with your own tools and the usual rules: anything that needs approval '
                f'(emails, risky changes) still asks here. {tail} (This is not a new message from the person.)')
        run = await SW.resume_turn(A, wire['id'], chat_id, f'[▶️ Execute #{i}] {str(d.get("title"))[:150]}', text)
        if not run:
            await A.ISS.update_one(mine, {'$unset': {'exec_until': '', 'exec_by': ''}})
            await log(A, T, d, me, {'kind': 'comment',
                'text': f'Could not start: {person(A, me)} was busy for 15 minutes or has no brain. Tap Execute again later.'})
            return await SW.tell(A, wire['id'], chat_id, T, f'Mission #{i}: {person(A, me)} could not start (busy for 15 minutes, paused or no brain). Tap ▶️ Execute again later.')
        ctx, task = run
        await asyncio.wait([task])
        ok, reply = ctx.get('outcome') or ('failed', '')
        now = await A.ISS.find_one({'id': i, 'tenant_id': T}, {'_id': 0}) or d
        await A.ISS.update_one(mine, {'$unset': {'exec_until': '', 'exec_by': ''}})
        if now.get('status') == 'open' and (reply or '').strip():  # the agent did not mark it done: keep its report on the issue
            r = reply.strip()
            await log(A, T, now, me, {'kind': 'comment',
                'text': ('Report: ' if ok == 'done' else 'The run failed: ') + (r if len(r) <= DONE_TAIL else r[:DONE_TAIL] + ' …')})
    except Exception as e: print('issue execute', i, type(e).__name__, e, flush=True)


async def display_name(A, T, x):
    """A name to show for who made a change: an agent's name; for a person (email, or 'captain' = the Palverse owner) the name in
    their workspace membership, else the name of the Telegram account they linked to one of the workspace's agents, else the
    part of the email before @. Never the email itself."""
    if not x or A.BOT_T.get(x) == T or '@' not in str(x) and x != 'captain': return who_name(A, T, x)
    email = getattr(A, 'OWNER_EMAIL', None) if x == 'captain' else x
    try:
        mem = getattr(A, 'MEM', None)
        m = await mem.find_one({'tenant_id': T, 'email': email}, {'name': 1, 'display_name': 1}) if mem is not None and email else None
        nm = clean((m or {}).get('name') or (m or {}).get('display_name'), 60)
        if nm: return nm
        import staff_wiring as SW
        wires = [w['id'] async for w in SW.W(A).find({'tenant_id': T}, {'id': 1})]
        async for c in SW.C(A).find({'wid': {'$in': wires}, 'paired_by': email}).sort('last_at', -1).limit(1):
            nm = clean((c.get('user') or {}).get('name'), 60)
            if nm: return nm
    except Exception as e: print('issue name', type(e).__name__, flush=True)
    return 'the Palverse owner' if x == 'captain' else str(email or x).split('@')[0]


async def agent_where(A, T, staff):
    import webhooks as WHK
    return await WHK.agent_chat(A, T, staff)


async def person_where(A, T, x):
    """A person who raised an issue (email; 'captain' = the Palverse owner): the chat they linked to one of the workspace's agents
    and used last. None when they have none (they see the change in the Missions panel)."""
    import staff_wiring as SW
    email = A.OWNER_EMAIL if x == 'captain' else x
    if '@' not in str(email): return None
    wires = {w['id']: w async for w in SW.W(A).find({'tenant_id': T})}
    if not wires: return None
    conv = None
    async for c in SW.C(A).find({'wid': {'$in': list(wires)}, 'paired_by': email}).sort('last_at', -1).limit(1): conv = c
    if not conv: return None
    wire = wires[conv['wid']]; ch = SW.CHANNELS.get((wire.get('channel') or {}).get('type'))
    return (wire, ch, conv['chat_id']) if ch else None


async def keep_note(A, wire, chat_id, hint):
    import staff_wiring as SW
    n = A.now_ms()
    await SW.C(A).update_one({'wid': wire['id'], 'chat_id': chat_id}, {'$push': {
        'log': {'$each': [{'r': 'assistant', 't': hint[:1500], 'ts': n, 'by': 'Palverse'}], '$slice': -SW.LOG_KEEP},
        'notes': {'$each': [{'t': hint[:1500], 'ts': n}], '$slice': -20}}})


# ---------------------------------------------------------------- /api/agent/issues (per-turn skill token, scope issues)
async def api(A, req, p, method, tok):
    """GET ?status=&assignee=&raised_by=&type= · GET /agents · POST {type, title, description, priority, assignee} · GET /<id> ·
    PUT /<id> {title, description, type, priority} · POST /<id>/comment {comment} · POST /<id>/assign {assignee, note} ·
    POST /<id>/status {status, note} · GET /<id>/attachments/<file id>. Create, edit and comment take images / files:
    [{name, data(base64)}] (at most 3 of each); edit also takes remove: [attachment ids] (on the issue itself)."""
    T, me, chat, J = tok['tenant_id'], tok['staff'], tok.get('chat') or {}, A.J
    sub = p[len('/api/agent/issues'):]
    try:
        if sub == '/agents' and method == 'GET':
            return J(200, {'you': me, 'agents': await roster(A, T)})
        if sub == '' and method == 'GET': return J(200, await listing(A, T, me, req.query_params))
        if sub == '' and method == 'POST': return J(201, {'issue': full(A, me, chat, await create(A, T, me, chat, await body(A, req, BIG)))})
        m = re.fullmatch(r'/(\d{1,9})(?:/(comment|assign|status)|/attachments/([0-9a-f]{32}))?', sub)
        if not m: return J(404, {'error': 'unknown issues endpoint'})
        d = await A.ISS.find_one({'id': int(m[1]), 'tenant_id': T}, {'_id': 0})
        if not d: return J(404, {'error': f'no mission #{m[1]} in this workspace'})
        act = m[2]
        if m[3]: return await download(A, T, d, m[3]) if method == 'GET' else J(405, {'error': 'method not allowed'})
        if not act and method == 'GET': return J(200, {'issue': full(A, me, chat, d)})
        if not act and method in ('PUT', 'PATCH'): return J(200, {'issue': full(A, me, chat, await edit(A, T, me, chat, d, await body(A, req, BIG)))})
        if method != 'POST' or not act: return J(405, {'error': 'method not allowed'})
        o = await body(A, req, BIG if act == 'comment' else 8192); note = clean(o.get('note') or o.get('comment'), NOTE_MAX)
        if act == 'comment':
            if not note and not o.get('images') and not o.get('files'): raise IssueError(400, 'write the comment (or attach images / files)')
            ims, fls = await attach(A, T, o, d['id'])
            d = await log(A, T, d, me, {'kind': 'comment', 'text': note + asked(chat), **({'images': ims} if ims else {}), **({'files': fls} if fls else {})})
        elif act == 'assign': d = await assign(A, T, me, chat, d, o.get('assignee'), note)
        else: d = await set_status(A, T, me, chat, d, o.get('status'), note, clean(o.get('approval'), NOTE_MAX))
        return J(200, {'issue': full(A, me, chat, d)})
    except IssueError as e: return J(e.code, {'error': str(e)})


AGENT_MD_CUT = 1500  # characters of each agent's AGENT.md shown in issue.py agents


async def roster(A, T):
    """issue.py agents: every agent of the workspace with what it is for, so whoever hands out work can match it: its job and
    note, the tools it was given, and the start of its AGENT.md (its own instructions). A part that cannot be read is left out."""
    ids = team(A, T)
    out = [{'id': s, 'name': person(A, s), 'role': job(A, s), **({'note': bot(A, s)['note']} if bot(A, s).get('note') else {})} for s in ids]
    db = getattr(A, 'db', None)
    if db is None: return out
    try:
        import staff_wiring as SW
        tools = {w['staff']: (w.get('brain') or {}).get('tools') or [] async for w in SW.W(A).find({'tenant_id': T, 'staff': {'$in': ids}}, {'staff': 1, 'brain.tools': 1})}
        try: idx = SW.skill_index(await SW.skills_catalog(A, tenant=T))
        except Exception: idx = {}
        for x in out:
            x['tools'] = [{'id': t, 'name': (idx.get(t) or {}).get('label') or t, **({'does': idx[t]['summary']} if (idx.get(t) or {}).get('summary') else {})}
                          for t in tools.get(x['id'], [])]
    except Exception as e: print('roster tools', type(e).__name__, e, flush=True)
    try:
        import remote_agents as RAG
        async def md(s):
            code, d = await RAG.remote(A, 'GET', f'/agent/{T}/{s}/instructions', None, 15)
            return (d.get('text') or '').strip() if code == 200 and isinstance(d, dict) else ''
        got = await asyncio.wait_for(asyncio.gather(*(md(x['id']) for x in out), return_exceptions=True), 30)
        for x, t in zip(out, got):
            if isinstance(t, str) and t:
                x['agent_md'] = t if len(t) <= AGENT_MD_CUT else t[:AGENT_MD_CUT] + ' …'
    except Exception as e: print('roster AGENT.md', type(e).__name__, e, flush=True)
    return out


async def listing(A, T, me, qp):
    q = {'tenant_id': T}
    st = [x.strip() for x in str(qp.get('status') or '').split(',') if x.strip()]
    if st == ['active']: st = list(ACTIVE)
    if st:
        if set(st) - set(ACTIVE + FINAL): raise IssueError(400, 'status is one or more of ' + ', '.join(ACTIVE + FINAL) + ', or active')
        q['status'] = {'$in': st}
    for k in ('assignee', 'raised_by'):
        if qp.get(k): q[k] = agent(A, T, me, qp[k])
    if qp.get('type'):
        if qp['type'] not in A.ISS_TYPES: raise IssueError(400, 'type is bug or feature')
        q['type'] = qp['type']
    rows = [brief(A, d) async for d in A.ISS.find(q, {'_id': 0, 'history': 0}).sort('id', -1).limit(LIST_MAX + 1)]
    return {'issues': rows[:LIST_MAX], 'more': len(rows) > LIST_MAX, 'you': me}


def fields(A, o, d=None):
    """title, description, type, priority as given (create: all, with defaults; edit: only those present)."""
    s = {}
    if d is None or 'title' in o:
        s['title'] = clean(re.sub(r'\s+', ' ', str(o.get('title') or '')), TITLE_MAX)
        if not s['title']: raise IssueError(400, 'a mission needs a title')
    if d is None or 'description' in o: s['description'] = clean(o.get('description'), DESC_MAX)
    if d is None or 'type' in o:
        s['type'] = o.get('type') or 'feature'
        if s['type'] not in A.ISS_TYPES: raise IssueError(400, 'type is bug or feature')
    if d is None or 'priority' in o:
        s['priority'] = {'medium': 'med', 'normal': 'med'}.get(o.get('priority'), o.get('priority') or 'med')
        if s['priority'] not in A.ISS_PRI: raise IssueError(400, 'priority is low, med or high')
    return s


async def create(A, T, me, chat, o):
    s = fields(A, o)
    to = agent(A, T, me, o['assignee']) if o.get('assignee') else None
    if await A.plan_block(T, 'issues_day'): raise IssueError(429, 'the daily limit for new missions is reached; try again tomorrow, or the owner can upgrade the plan')
    u = await A.VER.find_one({'status': 'current', 'tenant_id': T}) or await A.VER.find_one({'status': 'upcoming', 'tenant_id': T}, sort=[('order', 1)])
    st = 'approved' if for_person(chat) else 'proposed'
    r = await A.CNT.find_one_and_update({'_id': 'issues'}, {'$inc': {'seq': 1}}, upsert=True, return_document=ReturnDocument.AFTER); n = A.now_ms()
    h = [{'ts': n, 'by': me, 'kind': 'status', 'to': 'proposed', 'text': 'created' + asked(chat)}]
    if st == 'approved': h.append({'ts': n, 'by': me, 'kind': 'status', 'from': 'proposed', 'to': 'approved', 'text': f'approved: created for the {chat.get("role")}'})
    if to: h.append({'ts': n, 'by': me, 'kind': 'edit', 'text': f'assigned to {to}', 'assignee': to})
    ims, fls = await attach(A, T, o, r['seq'])
    ten = await A.TEN.find_one({'id': T}) or {}
    d = {'id': r['seq'], 'tenant_id': T, 'product': getattr(A, 'DEF_PRODUCT', '') if T == A.DEF_T and getattr(A, 'DEF_PRODUCT', '') else ten.get('name', T), **s, 'raised_by': me,
         'target_version': u['name'] if u else None, 'assignee': to, 'status': st, 'source': {'agent': me}, 'created': n, 'updated': n, 'history': h,
         **({'images': ims} if ims else {}), **({'files': fls} if fls else {})}
    await A.ISS.insert_one(dict(d))
    await A.iss_event(me, 'message', f'{"Created" if st == "approved" else "Proposed"} {s["type"]} #{d["id"]}: {s["title"]}' + (f' → {person(A, to)}' if to else ''), T)
    d.pop('_id', None)
    spawn(A, T, {**d, 'assignee': None}, d, me)  # the new assignee hears of it
    return d


async def edit(A, T, me, chat, d, o):
    if d['status'] in FINAL: raise IssueError(409, f'#{d["id"]} is {d["status"]}; reopen it first')
    if not may_change(d, me, chat): raise IssueError(403, f'only the owner of #{d["id"]} ({d.get("raised_by")}) or its assignee may edit it; add a comment instead')
    s = {k: v for k, v in fields(A, o, d).items() if v != d.get(k)}
    gone = {str(x) for x in (o.get('remove') or [])} if isinstance(o.get('remove'), list) else set()
    mine = {a.get('id') for a in (d.get('images') or []) + (d.get('files') or [])}
    if gone - mine: raise IssueError(400, 'remove takes ids of attachments on the issue itself (issue.py show lists them; a comment\'s stay)')
    ims, fls = await attach(A, T, o, d['id'])
    keep_i = [a for a in d.get('images') or [] if a.get('id') not in gone] + ims
    keep_f = [a for a in d.get('files') or [] if a.get('id') not in gone] + fls
    if len(keep_i) > ISSUE_IMG_MAX or len(keep_f) > ISSUE_FILE_MAX:
        raise IssueError(400, f'a mission keeps at most {ISSUE_IMG_MAX} images and {ISSUE_FILE_MAX} files; remove some first, or attach them to a comment')
    what = list(s) + ([f'{len(ims)} image(s) added'] if ims else []) + ([f'{len(fls)} file(s) added'] if fls else []) + ([f'{len(gone)} attachment(s) removed'] if gone else [])
    if ims or gone: s['images'] = keep_i
    if fls or gone: s['files'] = keep_f
    if not what: raise IssueError(400, 'nothing to change (title, description, type, priority, images, files, remove)')
    return await log(A, T, d, me, {'kind': 'edit', 'text': 'edited ' + ', '.join(what) + asked(chat)}, s)


async def assign(A, T, me, chat, d, who, note):
    if d['status'] in FINAL: raise IssueError(409, f'#{d["id"]} is {d["status"]}; only active missions can be assigned')
    to = agent(A, T, me, who)
    if to == d.get('assignee'): raise IssueError(409, f'#{d["id"]} is already assigned to {person(A, to)}')
    text = f'reassigned {d.get("assignee") or "-"} → {to}' + (f': {note}' if note else '') + asked(chat)
    return await log(A, T, d, me, {'kind': 'edit', 'text': text, 'assignee': to}, {'assignee': to},
                     ('message', f'Assigned #{d["id"]}: {d["title"]} → {person(A, to)}' + (f' ({note})' if note else '')))


async def set_status(A, T, me, chat, d, to, note, ask=''):
    """ask: done, but the person's yes is needed before the next step (issue.py status N done --needs-approval "<question>")."""
    to = {'in_progress': 'open', 'reopen': 'open', 'start': 'open'}.get(to, to)
    if to not in AGENT_ST: raise IssueError(400, 'status is one of ' + ', '.join(AGENT_ST))
    if ask and to != 'done': raise IssueError(400, '--needs-approval goes with done: the work so far is finished and waits for a yes')
    if not may_change(d, me, chat):
        raise IssueError(403, f'only the owner of #{d["id"]} ({d.get("raised_by") or "-"}) or its assignee ({d.get("assignee") or "nobody"}) may change its status; '
                              'comment, or ask one of them')
    fr = d['status']
    if to == fr: raise IssueError(409, f'#{d["id"]} is already {fr}')
    if fr == 'proposed' and to in ('approved', 'rejected') and not for_person(chat):
        raise IssueError(403, 'approving or rejecting a proposed mission is for the workspace owner or an admin: they do it in the Missions panel, or ask you in their chat')
    if fr not in FROM[to]: raise IssueError(409, f'#{d["id"]} is {fr}; ' + ('it needs approval first' if fr == 'proposed' else f'it cannot become {to} from there'))
    if to == 'open' and fr in ('done', 'closed', 'rejected') and not note: raise IssueError(400, 'reopening needs a note saying why')
    s = {'status': to, **({'closed_by': me, 'closed_at': A.now_ms()} if to == 'closed' else {})}
    if ask: s['approval'] = {'ask': ask, 'by': me, 'ts': A.now_ms()}
    made = await workspace_refs(A, T, d.get('assignee') or me, note) if to == 'done' else []
    feed = {'open': ('task_started', f'Working on #{d["id"]}: {d["title"]}') if fr == 'approved' else ('message', f'Reopened #{d["id"]}: {note}'),
            'done': ('task_done', f'Done #{d["id"]} (awaiting review): {d["title"]}'), 'closed': ('message', f'Closed #{d["id"]}' + (f': {note}' if note else '')),
            'approved': ('message', f'Approved #{d["id"]}: {d["title"]}'), 'rejected': ('message', f'Rejected #{d["id"]}' + (f': {note}' if note else ''))}[to]
    return await log(A, T, d, me, {'kind': 'status', 'from': fr, 'to': to, 'text': note + asked(chat), **({'workspace': made} if made else {})}, s, feed)


FILE_REF = re.compile(r'(?<![\w/:.@-])((?:[\w.-]+/){0,4}[\w-][\w.-]{0,100}\.[A-Za-z0-9]{1,6})(?![\w/])')
REFS_MAX = 8
SUBFOLDERS_MAX = 15  # folders searched for a bare file name


async def workspace_refs(A, T, staff, text):
    """The files of the agent's workspace that a done note names (drafts-20261225.md, posts/winter.md): [{staff, path, name}],
    shown as the mission's deliverables. A name is kept only when that file is there (each folder is listed once, on the agent host)."""
    names = list(dict.fromkeys(m[1] for m in FILE_REF.finditer(text or '') if '://' not in m[1]))[:REFS_MAX]
    if not names or A.BOT_T.get(staff) != T: return []
    try:
        import remote_agents as RAG, workspace_files as WSF, urllib.parse
        cfg = RAG.config(A)
        if not cfg: return []
        seen, tree, out = {}, [], []
        async def files(folder):
            if folder not in seen:
                code, d = await asyncio.wait_for(asyncio.to_thread(WSF.call_json, cfg, 'GET', f'/agent/{T}/{staff}/workspace?' + urllib.parse.urlencode({'path': folder}), None, timeout=15), 20)
                ok = code == 200 and isinstance(d, dict)
                seen[folder] = {x['name'] for x in (d.get('entries') or []) if not x.get('dir')} if ok else set()
                if folder == '' and ok: tree[:] = (d.get('folders') or [])[:SUBFOLDERS_MAX]  # every folder of the workspace
            return seen[folder]
        await files('')
        for path in names:
            folder, _, name = path.rpartition('/')
            at = path if name in await files(folder) else None
            for sub in (tree if not folder and not at else []):  # a bare name: also its subfolders (drafts/…)
                if name in await files(sub): at = f'{sub}/{name}'; break
            if at: out.append({'staff': staff, 'path': at, 'name': name})
        return out
    except Exception as e: print('workspace refs', T, staff, type(e).__name__, flush=True); return []
