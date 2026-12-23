"""Agents → Chat (workspace owner/admin): the person's own chat with one of the agents, in a terminal-style window
(frontend/src/agentchat.js). It is a channel like Telegram (staff_wiring.AppChat): the chat is a staff_convos row with chat_id
'app:<email>', paired by that person, and every message goes through staff_wiring.inbound. So the commands (/help, /new, /stop,
/status, /automations, /brains...), the tools and their tokens, automations (they report back here), notices and webhook notes work
exactly as in the agent's Telegram chat. The chat shown is the row's app_log [{r: user|out|error|file, t, ts, m: status, name, fid}].
  GET    /api/agentchat                         the agents you can talk to (their brain, if any)
  GET    /api/agentchat/<staff>                 your chat with that agent: log, busy
  POST   /api/agentchat/<staff> {text}          send a message or a command (202; the reply shows up in the log)
  POST   /api/agentchat/<staff>/stop            stop the running turn (/stop)
  DELETE /api/agentchat/<staff>                 a new conversation (/new) with an empty chat
  GET    /api/agentchat/<staff>/file/<id>       a file the agent sent ([[send: path]]), as a download"""
import asyncio, re, time, urllib.parse

BASE = '/api/agentchat'


def now_ms(): return int(time.time() * 1000)


def image_type(b):  # PNG, JPEG, GIF or WebP by its first bytes, or None
    b = bytes(b[:12]) if b else b''
    return ('image/png' if b.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg' if b.startswith(b'\xff\xd8\xff') else 'image/gif' if b[:6] in (b'GIF87a', b'GIF89a')
            else 'image/webp' if b[:4] == b'RIFF' and b[8:12] == b'WEBP' else None)


async def api(A, req, path, method, email, tenant, role):
    if role not in ('owner', 'admin') and email != A.OWNER_EMAIL: return A.J(403, {'error': 'Chat is for the workspace owner and admins.'})
    import staff_wiring as SW
    sub = path[len(BASE):]
    if sub == '' and method == 'GET':
        out = []
        for b in A.tbots(tenant):
            w = await SW.W(A).find_one({'tenant_id': tenant, 'staff': b['id']})
            br = ((await SW.resolve_brain(A, w)).get('brain') if w else None) or {}
            person = (b.get('staffList') or [{}])[0].get('name') or b.get('name') or b['id']  # Mia, not Business Owner
            out.append({'staff': b['id'], 'name': person, 'role': b.get('name') if b.get('name') != person else '', 'boss': bool(b.get('default')),
                        'brain': br.get('name') or br.get('type') or None, **({'model': SW.model_label(br)} if br.get('type') else {})})
        return A.J(200, {'agents': out})
    m = re.fullmatch(r'/([A-Za-z0-9_-]{1,64})(?:/(stop)|/file/(af_[0-9a-f]{20}))?', sub)
    if not m or A.BOT_T.get(m[1]) != tenant: return A.J(404, {'error': 'Unknown agent.'})
    staff, chat_id = m[1], 'app:' + email
    wire = await SW.W(A).find_one({'tenant_id': tenant, 'staff': staff})
    key = ((wire or {}).get('id'), chat_id)
    running = bool(wire) and key in SW.RUNS and not SW.RUNS[key].done()
    if m[3]:  # a file from the agent
        if method != 'GET' or not wire: return A.J(404, {'error': 'Not found.'})
        f = await A.db.app_chat_files.find_one({'_id': m[3], 'wid': wire['id'], 'chat_id': chat_id})
        if not f: return A.J(404, {'error': 'File not found.'})
        from fastapi.responses import Response
        img = image_type(f['data'])
        if img and req.query_params.get('inline') == '1':  # shown in the chat (an image the agent sent, e.g. a screenshot); by its bytes, never SVG
            return Response(f['data'], media_type=img, headers={'content-disposition': 'inline', 'cache-control': 'private, max-age=3600',
                                                               'x-content-type-options': 'nosniff', 'content-security-policy': "sandbox; default-src 'none'"})
        return Response(f['data'], media_type='application/octet-stream', headers={
            'content-disposition': f"attachment; filename*=UTF-8''{urllib.parse.quote(f['name'], safe='')}", 'cache-control': 'private, no-store',
            'x-content-type-options': 'nosniff', 'content-security-policy': "sandbox; default-src 'none'"})
    if method == 'GET' and not m[2]:
        c = await SW.C(A).find_one({'wid': wire['id'], 'chat_id': chat_id}, {'app_log': 1, 'busy': 1, 'state.session': 1}) if wire else None
        sid = ((c or {}).get('state') or {}).get('session')  # its agent-host session: Chat shows its steps as Sessions does
        return A.J(200, {'log': (c or {}).get('app_log') or [], 'busy': running or bool((c or {}).get('busy')), **({'session': sid} if isinstance(sid, str) and sid.startswith('ra_') else {})})
    if not wire: return A.J(409, {'error': 'This agent has no brain yet. Give it one in Agent Settings.'})
    if method == 'POST' and m[2]: text, show = '/stop', False
    elif method == 'DELETE' and not m[2]:
        if running: return A.J(409, {'error': 'Stop the running message first.'})
        text, show = '/new', False
    elif method == 'POST':
        o = await A.jbody(req, 40000)
        text, show = (str(o.get('text') or '').strip() if isinstance(o, dict) else ''), True
        if not text or len(text) > 8000: return A.J(400, {'error': 'Write a message (up to 8,000 characters).'})
    else: return A.J(404, {'error': 'Not found.'})
    job = show and text != '/cancel' and await SW.waiting_job(A, wire['id'], chat_id)  # the reply goes to a background job's question
    if job and job['ask'].get('secret'): show_text = '•••• (sent to the job)'  # a password or code never stays in the chat
    else: show_text = text
    mm = await A.db.memberships.find_one({'tenant_id': tenant, 'email': email}) or {}
    who = {'id': email, 'name': (mm.get('name') or email.split('@')[0])[:60]}
    # the chat, paired by this person (their role in it comes from the workspace, as for a Telegram chat they linked)
    await SW.C(A).update_one({'wid': wire['id'], 'chat_id': chat_id}, {
        '$setOnInsert': {'tenant_id': tenant, 'staff': staff, 'title': 'Palverse chat', 'paired_by': email, 'paired_at': now_ms(), 'state': {}, 'busy': False},
        '$set': {'user': who, 'last_at': now_ms(), **({'app_log': []} if text == '/new' else {})},
        **({'$push': {'app_log': {'$each': [{'r': 'user', 'by': who['name'], 't': show_text, 'ts': now_ms()}], '$slice': -SW.APP_LOG_KEEP}}} if show else {})}, upsert=True)
    msg = SW.Inbound(chat_id, text, who, 'Palverse chat', 'private')
    asyncio.create_task(SW.safe_inbound(A, SW.app_wire(wire), msg))  # replies arrive in app_log (staff_wiring.AppChat)
    return A.J(202, {'ok': True})


async def ensure_indexes(A):
    await A.db.app_chat_files.create_index([('wid', 1), ('chat_id', 1)])
