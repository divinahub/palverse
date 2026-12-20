"""Validate workspace department membership before replacing the tenant configuration."""
def validate_departments(value, staff_ids):
    if not isinstance(value, list) or len(value) > 8:
        raise ValueError('Use up to 8 departments')
    result, seen, ids = [], set(), set()
    allowed = set(staff_ids)
    for d in value:
        if not isinstance(d, dict): raise ValueError('Invalid department')
        name, ident = d.get('name'), d.get('id')
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 60:
            raise ValueError('Department name must contain 1–60 characters')
        if not isinstance(ident, str) or not ident or len(ident) > 60 or ident in ids:
            raise ValueError('Invalid or duplicate department ID')
        members = d.get('staff', [])
        if not isinstance(members, list) or any(not isinstance(x, str) or x not in allowed for x in members):
            raise ValueError('Staff must belong to this workspace')
        if len(set(members)) != len(members) or seen.intersection(members):
            raise ValueError('Each staff member can belong to only one department')
        ids.add(ident); seen.update(members)
        result.append({'id': ident, 'name': name.strip(), 'staff': members})
    return result
