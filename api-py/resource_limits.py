"""Workspace resource limits, the same for every plan and every workspace (Palverse's own included). Set 2026-12-14.

  disk          1 GB: public files + Video Maker pictures, voice clips and videos + Facebook Post pictures + issue attachments
                (Palverse server) + every agent's workspace folder (work/) on the agent host
  cloud_brains  1: Brain Pool brains running on the agent host (Claude Code / Codex with the workspace's own account)
  local_brains  3: brains on the workspace's computers, through Palverse Agent
                (the platform owner can change both brain limits in Administration → System Settings, system_settings.py)
  computers     3: paired computers (Palverse Agent)

Things already over a limit stay; only adding more is refused. Usage is shown in ⚙ → Account → Usage (GET /api/billing `resources`).
"""
import asyncio, time

GB = 1024 ** 3
RES = (('disk', 'Disk used', GB), ('cloud_brains', 'Cloud Brains', 1), ('local_brains', 'Local Brains (via Palverse Agent)', 3), ('computers', 'Computers', 3))
LIMITS = {k: v for k, _, v in RES}
NAMES = {k: n for k, n, _ in RES}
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


async def limits(A):
    """The limits now: the defaults above, with the brain limits saved in System Settings."""
    import system_settings as SS
    return LIMITS | await SS.limits(A)


async def counts(A, T):
    return {'cloud_brains': await A.db.staff_brains.count_documents({'tenant_id': T, 'local_device': {'$exists': False}, 'type': {'$ne': 'api'}}),  # API brains use no agent host
            'local_brains': await local_brains(A, T), 'computers': await A.db.devices.count_documents({'tenant_id': T})}


async def usage(A, T):
    """For the Usage panel: {names, limits, usage, disk_parts, partial}."""
    d = await disk(A, T)
    return {'names': NAMES, 'limits': await limits(A), 'usage': {'disk': d['bytes'], **await counts(A, T)}, 'disk_parts': d['parts'], 'partial': d['partial']}


async def check(A, T, what, adding=1):
    """Raise LimitError when the workspace may not add `adding` more of `what` (bytes for disk)."""
    if getattr(A, 'SELF_HOSTED', False): return  # the self-hosted edition: its owner's own server, no limits
    if what == 'disk':
        used = (await disk(A, T))['bytes']
        if used + max(0, adding) > LIMITS['disk']:
            raise LimitError(f'This workspace has used {gb(used)} of its {gb(LIMITS["disk"])} of storage'
                             + (f' and this needs {gb(adding)} more' if adding > 1024 ** 2 else '') + '. Remove files you no longer need '
                             '(agent workspaces, public files, Video Maker media) first. See ⚙ → Account → Usage.', 507)
        return
    used, n = (await counts(A, T))[what], (await limits(A))[what]
    if used + adding > n:
        s = 's' if n != 1 else ''
        raise LimitError({'cloud_brains': 'Cloud Brains are turned off for workspaces. Run brains on your own computers with Palverse Agent.' if not n else
                                          f'A workspace can have {n} Cloud Brain{s}. Remove {"the one you have" if n == 1 else "one"} first, or run more brains on your own computers with Palverse Agent.',
                          'local_brains': 'Local Brains are turned off for workspaces.' if not n else
                                          f'A workspace can have {n} Local Brain{s} (via Palverse Agent). Remove one, or remove a computer, first.',
                          'computers': f'A workspace can have {n} computers. Remove one in ☰ → Computers first.'}[what])


async def block(A, T, what, adding=1):
    """None when allowed, else the refusal response (A.J)."""
    try: await check(A, T, what, adding)
    except LimitError as e: return A.J(e.code, {'error': str(e), 'limit': what})
    return None
