"""Platform console → Administration → System Settings (platform owner only).

Settings that apply to the whole platform, kept in one document of `system_settings`:
  {_id: 'limits', disk_mb, computers, cloud_brains, local_brains, github_repo_mb: int, updated: ms, by: email}
A setting that was never saved uses its default (the workspace limits from resource_limits.LIMITS):
  disk_mb         the storage a workspace may use, in MB (resource_limits 'disk', in bytes)
  computers       the most computers a workspace may pair (Palverse Agent); the platform's own workspaces have no limit
  cloud_brains    the most Cloud Brains (Brain Pool brains on the agent host) a workspace may have
  local_brains    the most Local Brains (through Palverse Agent) a workspace may have
  github_repo_mb  the largest GitHub repository (its downloaded archive, in MB) an agent may install a skill or pack from
                  (agent_manage.host_skills sends it to the agent host with each GitHub skill request)
They apply to every workspace (Palverse's own included); a workspace's own tighter limits (tenants.res_limits, e.g. free sign-ups)
still win. Lowering a limit removes nothing: a workspace already past it keeps what it has and only adding more is refused
(resource_limits.check).
"""
import resource_limits as RL

DOC = 'limits'
MAX = 50  # the highest value the page accepts for each count (brains, computers)
MB_MAX = 1024 * 1024  # sizes in MB: up to 1 TB (no real cap)
REPO_MB = 100  # GitHub repository size default
SPECS = {  # key: (name, default, min, max); the order of the page
    'cloud_brains': (RL.NAMES['cloud_brains'], RL.LIMITS['cloud_brains'], 0, MAX),
    'local_brains': (RL.NAMES['local_brains'], RL.LIMITS['local_brains'], 0, MAX),
}
EDITABLE = tuple(SPECS)
WORKSPACE = {'disk_mb': 'disk', 'computers': 'computers', 'cloud_brains': 'cloud_brains', 'local_brains': 'local_brains'}  # setting -> resource_limits key (those offered)
REPO_MB_MAX = MB_MAX


def spec(k):
    """-> (name, default, min, max) of a setting."""
    return SPECS[k]


def coll(A): return A.db.system_settings


async def saved(A):
    d = await coll(A).find_one({'_id': DOC}) or {}
    return {k: d[k] for k in EDITABLE if isinstance(d.get(k), int) and not isinstance(d.get(k), bool)}


async def limits(A):
    """The saved workspace limit overrides as resource_limits keys ({'disk': bytes, 'computers': n, …}) for the keys that were
    set (resource_limits applies the defaults)."""
    return {WORKSPACE[k]: v * RL.MB if k == 'disk_mb' else v for k, v in (await saved(A)).items() if k in WORKSPACE}


async def github_repo_mb(A):
    """The largest GitHub repository an agent may install from, in MB."""
    return (await saved(A)).get('github_repo_mb', REPO_MB)


async def view(A):
    d = await coll(A).find_one({'_id': DOC}) or {}
    have = await saved(A)
    return {'limits': {k: {'name': spec(k)[0], 'value': have.get(k, spec(k)[1]), 'default': spec(k)[1], 'min': spec(k)[2], 'max': spec(k)[3]}
                       for k in EDITABLE},
            'updated': d.get('updated'), 'by': d.get('by')}


def validate(body):
    if not isinstance(body, dict) or not isinstance(body.get('limits'), dict): raise ValueError('Send the limits to save.')
    out = {}
    for k, v in body['limits'].items():
        if k not in EDITABLE: raise ValueError(f'Unknown setting: {k}.')
        name, _, lo, hi = spec(k)
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError(f'{name} must be a whole number from {lo} to {hi}.')
        out[k] = v
    if not out: raise ValueError('Send the limits to save.')
    return out


async def api(A, req, p, method, email):
    """GET / PUT /api/admin/settings (the caller already checked: platform owner)."""
    if p != '/api/admin/settings': return None
    if method == 'GET': return A.J(200, await view(A))
    if method != 'PUT': return None
    try: new = validate(await A.jbody(req, 4000))
    except ValueError as e: return A.J(400, {'error': str(e)})
    await coll(A).update_one({'_id': DOC}, {'$set': new | {'updated': A.now_ms(), 'by': email}}, upsert=True)
    print('system settings:', email, new, flush=True)
    return A.J(200, await view(A))
