"""Interactive access to a paired desktop through the existing device job protocol."""
import asyncio
import datetime
import re
import os
import secrets

from devices import devs, jobs, now_ms, utc, ONLINE_MS, h

# One viewer per desktop. No auto-renewal after the tab stops requesting frames.
LEASE_MS = 65000
INPUT = {'click', 'move', 'scroll', 'drag', 'key', 'type'}


def arguments(kind, body, view):
    if kind == 'type':
        text = body.get('text')
        if isinstance(text, str) and 0 < len(text) <= 2000 and '\x00' not in text:
            return {'text': text}
    elif kind == 'key':
        keys = body.get('keys')
        if isinstance(keys, str) and re.fullmatch(r'(?:(?:ctrl|cmd|win|alt|shift)\+){0,4}(?:[a-z0-9]{1,14}|[-=,./;])', keys):
            return {'keys': keys}
    elif kind in INPUT:
        args = {}
        for key in (('x', 'y', 'x2', 'y2') if kind == 'drag' else ('x', 'y')):
            n = body.get(key)
            if type(n) is not int or not 0 <= n < view['width' if key[0] == 'x' else 'height']:
                raise ValueError
            args[key] = n
        if kind == 'click':
            args.update(button='right' if body.get('button') == 'right' else 'left', double=body.get('double') is True)
        if kind == 'scroll':
            for key in ('dx', 'dy'):
                n = body.get(key, 0)
                if type(n) is not int or abs(n) > 50: raise ValueError
                args[key] = n
        return args
    raise ValueError


def stun_url():
    # No third-party service by default. A deployment may specify its own STUN endpoint.
    value = os.environ.get('PV_DESKTOP_STUN', '')
    return value if re.fullmatch(r'stun:[a-zA-Z0-9.-]+:[0-9]{1,5}', value) else None


async def request(A, req, tenant, email, device):
    J = A.J
    body = await A.jbody(req, 65536)
    if not isinstance(body, dict) or not isinstance(body.get('session'), str) or not re.fullmatch('[a-f0-9]{32}', body['session']):
        return J(400, {'error': 'Invalid desktop session.'})
    kind = body.get('kind')
    if not isinstance(kind, str) or kind not in INPUT | {'start', 'frame', 'close', 'control', 'view', 'offer', 'keep', 'fallback'}:
        return J(400, {'error': 'Unknown desktop action.'})
    token = h(body['session'])
    target = {'tenant_id': tenant, 'id': device}
    active = {**target, 'viewer.token': token, 'viewer.owner': email}
    private = {'device': device, 'tenant_id': tenant, 'viewer': token}
    async def disconnect():
        await devs(A).update_one(active, {'$unset': {'viewer': ''}})
        await jobs(A).delete_many(private)

    if kind == 'close':
        await disconnect()
        return J(200, {'ok': True})
    now = now_ms()
    ready = {**target, 'paused': {'$ne': True}, 'service': {'$in': [None, 'desktop']},
             'last_seen': {'$gt': now - ONLINE_MS}}
    if kind == 'start':
        desktop = await devs(A).find_one({**ready, 'os': re.compile('^(?:windows|mac|darwin)', re.I)})
        if not desktop:
            return J(409, {'error': 'Choose an online, unpaused desktop app in this workspace.'})
        view = {'owner': email, 'token': token, 'until': now + LEASE_MS, 'control': False,
                'label': 'Workspace owner ' + email + ' · ' + secrets.token_hex(4)}
        lock = await devs(A).update_one({**ready, '$or': [{'viewer': None}, {'viewer.until': {'$lte': now}}]},
                                        {'$set': {'viewer': view}})
        if not lock.modified_count: return J(409, {'error': 'A viewer is already connected. Close it or wait a minute.'})
        return J(200, {'ok': True, 'video': bool(desktop.get('rtc_video')),
                       'stun': stun_url()})

    valid = {**active, **ready, 'viewer.until': {'$gt': now}}
    ended = {'error': 'Desktop session ended. Check the computer and reopen it.'}
    if kind == 'offer':
        sdp = body.get('sdp')
        if not isinstance(sdp, str) or len(sdp) > 48000 or not sdp.startswith('v=0') or sdp.count('m=') != 1 or 'm=video ' not in sdp:
            return J(400, {'error': 'Expected one video offer.'})
        ident = 'dj_' + secrets.token_hex(6)
        d = await devs(A).find_one_and_update({**valid, 'rtc_video': True, 'viewer.width': {'$exists': True},
            'viewer.video': None}, {'$set': {'viewer.video': ident, 'viewer.video_until': now + 18000}})
        if not d: return J(409, ended)
        try:
            await jobs(A).insert_one({**private, 'id': ident, 'staff_name': d['viewer']['label'], 'by': email,
                'kind': 'viewer_video', 'args': {'sdp': sdp, 'stun': stun_url(), 'width': d['viewer']['width'],
                    'height': d['viewer']['height']}, 'summary': 'Live desktop video', 'status': 'queued',
                'created': now, 'deadline': now + 12000, 'expire_at': utc() + datetime.timedelta(seconds=20)})
            while now_ms() < now + 12000:
                job = await jobs(A).find_one({'id': ident}, {'status': 1, 'result': 1})
                if not job or job['status'] == 'denied':
                    await disconnect()
                    return J(409, ended)
                if job['status'] in ('failed', 'done'):
                    result = job.get('result')
                    answer = result.get('sdp') if isinstance(result, dict) else None
                    if job['status'] == 'done' and isinstance(answer, str) and len(answer) <= 48000:
                        return J(200, {'sdp': answer})
                    break
                await asyncio.sleep(.06)
            await devs(A).update_one({**active, 'viewer.video': ident}, {'$unset': {'viewer.video': '', 'viewer.video_until': ''}})
            return J(200, {'sdp': None})
        finally:
            await jobs(A).delete_one({'id': ident})
    if kind == 'keep':
        r = await devs(A).update_one({**valid, 'rtc_video': True, 'viewer.video': {'$exists': True},
            'viewer.video_until': {'$gt': now}}, {'$set': {'viewer.video_until': now + 8000, 'viewer.until': now + LEASE_MS}})
        return J(200, {'ok': True}) if r.matched_count else J(409, ended)
    if kind == 'fallback':
        r = await devs(A).update_one(valid, {'$unset': {'viewer.video': '', 'viewer.video_until': ''}})
        return J(200, {'ok': True}) if r.matched_count else J(409, ended)
    if kind in ('control', 'view'):
        if kind == 'control': valid['viewer.width'] = {'$exists': True}
        r = await devs(A).update_one(valid, {'$set': {'viewer.control': kind == 'control'}})
        if not r.matched_count: return J(409, ended)
        if kind == 'view': await jobs(A).delete_many({**private, 'kind': {'$in': sorted(INPUT)}, 'status': 'queued'})
        return J(200, {'ok': True})

    frame = kind == 'frame'
    lane = 'viewer.frame' if frame else 'viewer.input'
    if not frame: valid.update({'viewer.control': True, 'viewer.width': {'$exists': True}})
    ident = 'dj_' + secrets.token_hex(6)
    d = await devs(A).find_one_and_update({**valid, lane: None}, {'$set': {lane: ident, 'viewer.until': now + LEASE_MS}})
    if not d: return J(409, ended)
    try:
        try: args = {'viewer': True} if frame else arguments(kind, body, d['viewer'])
        except ValueError: return J(400, {'error': 'Invalid desktop input.'})
        # The desktop client still enforces Ask/Auto, local Stop and screen permissions.
        deadline = now + (55000 if frame or d.get('mode') != 'auto' else 5000)
        await jobs(A).insert_one({**private, 'id': ident, 'staff_name': d['viewer']['label'], 'by': email,
            'kind': 'screenshot' if frame else kind, 'args': args, 'status': 'queued', 'created': now,
            'summary': 'Live desktop · ' + ('view screen' if frame else kind), 'deadline': deadline,
            'expire_at': utc() + datetime.timedelta(seconds=70)})
        while now_ms() < deadline:
            job = await jobs(A).find_one({'id': ident}, {'status': 1, 'error': 1, 'result': 1})
            if not job: return J(409, ended)
            if job['status'] in ('denied', 'failed'):
                await disconnect()
                return J(409, {'error': job.get('error') or 'The desktop rejected this request.'})
            if job['status'] == 'done':
                if not frame: return J(200, {'ok': True})
                r = job.get('result')
                if not isinstance(r, dict) or not isinstance(r.get('data'), str) or not all(
                        type(r.get(k)) is int and 0 < r[k] <= 65536 for k in ('width', 'height')):
                    return J(502, {'error': 'The desktop sent an invalid screenshot.'})
                saved = await devs(A).update_one({**valid, lane: ident}, {'$set': {
                    'viewer.width': r['width'], 'viewer.height': r['height']}})
                if not saved.matched_count: return J(409, ended)
                return J(200, {k: r.get(k) for k in ('data', 'width', 'height', 'mouse')})
            await asyncio.sleep(.06)
        await disconnect()
        return J(504, {'error': 'Computer timed out. Check the approval prompt on the desktop.'})
    finally:
        await jobs(A).delete_one({'id': ident})
        await devs(A).update_one({**active, lane: ident}, {'$unset': {lane: ''}})
