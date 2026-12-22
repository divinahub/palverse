"""Workspace resource limits, the same for every plan and every workspace (Palverse's own included). Set 2026-12-14.

  disk          1 GB: public files + Video Maker pictures, voice clips and videos + Facebook Post pictures + issue attachments
                (Palverse server) + every agent's workspace folder (work/) on the agent host
  cloud_brains  1: Brain Pool brains running on the agent host (Claude Code / Codex with the workspace's own account)
  local_brains  3: brains on the workspace's computers, through Palverse Agent
  computers     3: paired computers (Palverse Agent); none for the platform's own workspaces and any the platform owner owns
                (app.plan_exempt, 2026-12-22)

The platform owner can change each of these in Administration → System Settings (system_settings.py, 2026-12-22).
Things already over a limit stay; only adding more is refused. Usage is shown in ⚙ → Account → Usage (GET /api/billing `resources`).

A workspace may carry its own tighter limits in tenants.res_limits (Palverse Cloud's free sign-ups, 2026-12-21: FREE below):
  disk 100 MB, and `brains` 1: every brain of the workspace together (Cloud, Local and Direct API brains).
"""
import asyncio, time

GB = 1024 ** 3
RES = (('disk', 'Disk used', GB), ('cloud_brains', 'Cloud Brains', 1), ('local_brains', 'Local Brains (via Palverse Agent)', 3), ('computers', 'Computers', 3))
LIMITS = {k: v for k, _, v in RES}
NAMES = {k: n for k, n, _ in RES}
MB = 1024 ** 2
FREE = {'disk': 100 * MB, 'brains': 1}  # tenants.res_limits of a workspace made by free sign-up (app.py self_signup)
CACHE_S = 60  # disk usage is summed at most once a minute per workspace (file stats + the agent host)
_disk = {}    # tenant -> (time, {'bytes', 'parts', 'partial'})


class LimitError(Exception):
    def __init__(self, msg, code=409): super().__init__(msg); self.code = code


def gb(n): return f'{n / GB:.2f} GB' if n >= GB / 10 else f'{n / 1024 ** 2:.0f} MB'


async def _stat_sum(A, coll, T):
    """Bytes of the files a collection's rows point to ('file', relative path in blobstore): the row's 'size', else the file's
    (rows from before sizes were kept; deploy/migrations/mig_r2.py fills them, so R2 is rarely asked)."""
    import blobstore as BS
    rows = [x async for x in coll.find({'tenant_id': T, 'file': {'$type': 'string'}}, {'file': 1, 'size': 1})]
    known = sum(x['size'] for x in rows if isinstance(x.get('size'), int))
    rels = [x['file'] for x in rows if not isinstance(x.get('size'), int)]
    def total(): return sum(BS._size(r) or 0 for r in rels)
    return known + (await asyncio.to_thread(total) if rels else 0)


async def _agent_host(A, T):
    """Bytes in the workspace's agents' work/ folders on the agent host; None when it does not answer."""
    import remote_agents as RAG
    try: code, d = await RAG.remote(A, 'GET', f'/tenant/{T}/usage', timeout=20)
    except Exception as e: print('disk usage: agent host', type(e).__name__, flush=True); return None
    return int(d.get('bytes') or 0) if code == 200 and isinstance(d, dict) else None


async def disk(A, T, fresh=False):
    hit = _disk.get(T)
    if hit and not fresh and time.time() - hit[0] < CACHE_S: return hit[1]
    db = A.db
    files = sum([x.get('size', 0) async for x in db.agent_files.find({'tenant_id': T}, {'size': 1})])
    media = await _stat_sum(A, db.vm_images, T) + await _stat_sum(A, db.vm_audio, T) + await _stat_sum(A, db.fp_images, T)
    rids = [x['id'] async for x in db.vm_render.find({'tenant_id': T}, {'id': 1})]
    video = sum([x.get('length', 0) async for x in db['vm_video.files'].find({'metadata.render': {'$in': rids}}, {'length': 1})]) if rids else 0
    issues = sum([x.get('length', 0) async for x in db['issue_images.files'].find({'metadata.tenant_id': T}, {'length': 1})])
    host = await _agent_host(A, T)
    away = host is None
    if away and hit: host = hit[1]['parts'].get('agents', 0)  # keep the last known value when the agent host is away
    parts = {'agents': host or 0, 'public_files': files, 'media': media + video, 'issues': issues}
    out = {'bytes': sum(parts.values()), 'parts': parts, 'partial': away}
    _disk[T] = (time.time(), out)
    return out


def forget(T): _disk.pop(T, None)  # after a write, so the next check counts it


async def local_brains(A, T):
    """Local brains whose computer is still paired (a removed computer's brains do not count)."""
    devs = [d['id'] async for d in A.db.devices.find({'tenant_id': T}, {'id': 1})]
    return await A.db.staff_brains.count_documents({'tenant_id': T, 'local_device': {'$in': devs}}) if devs else 0


async def limits(A, T=None):
    """The limits now: the defaults above, with the limits saved in System Settings; with T, that workspace's own
    tighter ones (tenants.res_limits) on top."""
    import system_settings as SS
    out = LIMITS | await SS.limits(A)
    if T:
        t = await A.db.tenants.find_one({'id': T}, {'_id': 0, 'res_limits': 1}) or {}
        own = t.get('res_limits') if isinstance(t.get('res_limits'), dict) else {}
        for k, v in own.items():
            if isinstance(v, int) and not isinstance(v, bool) and v >= 0: out[k] = min(v, out[k]) if k in out else v
    return out


async def exempt(A, T):
    """The platform's own workspaces, those the platform owner owns, and any marked plan_exempt (app.plan_exempt)."""
    pe = getattr(A, 'plan_exempt', None)
    return bool(pe and await pe(T))


async def counts(A, T):
    cloud, local = (await A.db.staff_brains.count_documents({'tenant_id': T, 'local_device': {'$exists': False}, 'type': {'$ne': 'api'}}),  # API brains use no agent host
                    await local_brains(A, T))
    api = await A.db.staff_brains.count_documents({'tenant_id': T, 'local_device': {'$exists': False}, 'type': 'api'})
    return {'cloud_brains': cloud, 'local_brains': local, 'brains': cloud + local + api, 'computers': await A.db.devices.count_documents({'tenant_id': T})}


async def usage(A, T):
    """For the Usage panel: {names, limits, usage, disk_parts, partial}."""
    d = await disk(A, T)
    L, c = await limits(A, T), await counts(A, T)
    if 'brains' not in L: c.pop('brains')  # only a workspace with its own total-brain limit shows the total
    if await exempt(A, T): L['computers'] = None  # no limit
    return {'names': NAMES | ({'brains': 'Brains (all kinds)'} if 'brains' in L else {}), 'limits': L, 'usage': {'disk': d['bytes'], **c},
            'disk_parts': d['parts'], 'partial': d['partial']}


async def check(A, T, what, adding=1):
    """Raise LimitError when the workspace may not add `adding` more of `what` (bytes for disk)."""
    if getattr(A, 'SELF_HOSTED', False): return  # the self-hosted edition: its owner's own server, no limits
    L = await limits(A, T)
    if what == 'disk':
        used = (await disk(A, T))['bytes']
        if used + max(0, adding) > L['disk']:
            raise LimitError(f'This workspace has used {gb(used)} of its {gb(L["disk"])} of storage'
                             + (f' and this needs {gb(adding)} more' if adding > 1024 ** 2 else '') + '. Remove files you no longer need '
                             '(agent workspaces, public files, Video Maker media) first. See ⚙ → Account → Usage.', 507)
        return
    c = await counts(A, T)
    if what in ('cloud_brains', 'local_brains', 'brains') and 'brains' in L and c['brains'] + adding > L['brains']:
        n = L['brains']
        raise LimitError(f'The free Palverse Cloud plan has {n} brain{"s" if n != 1 else ""}. Delete the one you have first to add another.'
                         if n == 1 else f'This workspace can have {n} brains. Delete one first.')
    if what == 'brains': return
    if what == 'computers' and await exempt(A, T): return  # the platform admin's workspaces pair any number of computers
    used, n = c[what], L[what]
    if used + adding > n:
        s = 's' if n != 1 else ''
        raise LimitError({'cloud_brains': 'Cloud Brains are turned off for workspaces. Run brains on your own computers with Palverse Agent.' if not n else
                                          f'A workspace can have {n} Cloud Brain{s}. Remove {"the one you have" if n == 1 else "one"} first, or run more brains on your own computers with Palverse Agent.',
                          'local_brains': 'Local Brains are turned off for workspaces.' if not n else
                                          f'A workspace can have {n} Local Brain{s} (via Palverse Agent). Remove one, or remove a computer, first.',
                          'computers': 'Pairing computers is turned off for workspaces.' if not n else
                                       f'A workspace can have {n} computer{s}. Remove one in ☰ → Computers first.'}[what])


async def block(A, T, what, adding=1):
    """None when allowed, else the refusal response (A.J)."""
    try: await check(A, T, what, adding)
    except LimitError as e: return A.J(e.code, {'error': str(e), 'limit': what})
    return None
