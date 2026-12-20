"""Platform console → Administration → System Settings (platform owner only).

Settings that apply to the whole platform, kept in one document of `system_settings`:
  {_id: 'limits', cloud_brains: int, local_brains: int, updated: ms, by: email}
A setting that was never saved uses its default from resource_limits.RES. Only the brain limits can be set here for now:
  cloud_brains  the most Cloud Brains (Brain Pool brains on the agent host) a workspace may have
  local_brains  the most Local Brains (through Palverse Agent) a workspace may have
They apply to every workspace (Palverse's own included). Lowering one removes nothing: a workspace already past it keeps its
brains and only adding more is refused (resource_limits.check).
"""
import resource_limits as RL

DOC = 'limits'
EDITABLE = ('cloud_brains', 'local_brains')
MAX = 50  # the highest value the page accepts for each


def coll(A): return A.db.system_settings


async def limits(A):
    """The saved limit overrides: {key: int} for the keys that were set (resource_limits applies the defaults)."""
    d = await coll(A).find_one({'_id': DOC}) or {}
    return {k: d[k] for k in EDITABLE if isinstance(d.get(k), int) and not isinstance(d.get(k), bool)}


async def view(A):
    d = await coll(A).find_one({'_id': DOC}) or {}
    saved = await limits(A)
    return {'limits': {k: {'name': RL.NAMES[k], 'value': saved.get(k, RL.LIMITS[k]), 'default': RL.LIMITS[k], 'max': MAX}
                       for k in EDITABLE},
            'updated': d.get('updated'), 'by': d.get('by')}


def validate(body):
    if not isinstance(body, dict) or not isinstance(body.get('limits'), dict): raise ValueError('Send the limits to save.')
    out = {}
    for k, v in body['limits'].items():
        if k not in EDITABLE: raise ValueError(f'Unknown setting: {k}.')
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= MAX:
            raise ValueError(f'{RL.NAMES[k]} must be a whole number from 0 to {MAX}.')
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
