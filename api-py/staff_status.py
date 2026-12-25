"""Execution state independent of chat, issues and character animation. Times are milliseconds."""
HEARTBEAT_MS = 90_000
TASK_EVENTS = {'task_queued': 'queued', 'task_started': 'working', 'task_progress': 'working',
               'task_waiting': 'waiting', 'task_done': 'done', 'task_failed': 'failed'}
TERMINAL = {'done', 'failed'}
LABELS = {'not_connected': 'Not connected', 'offline': 'Offline', 'idle': 'Idle', 'queued': 'Queued',
          'working': 'Working', 'waiting': 'Waiting', 'failed': 'Failed', 'unknown': 'Unknown'}

def task_fields(event):
    """Legacy events remain accepted but cannot establish execution state."""
    fields = {}
    for key in ('task_id', 'attempt_id'):
        value = event.get(key)
        if value is not None:
            if not isinstance(value, str) or not 1 <= len(value) <= 120:
                raise ValueError(key + ' must contain 1–120 characters')
            fields[key] = value
    if bool(fields.get('task_id')) != bool(fields.get('attempt_id')):
        raise ValueError('task_id and attempt_id must be supplied together')
    if event.get('type') in ('task_queued', 'task_progress', 'task_waiting', 'task_failed') and not fields:
        raise ValueError('task_id and attempt_id are required for this event')
    return fields

def transition(old, event):
    """Reject duplicate starts, old reports, and resurrection of a finished attempt."""
    typ = event['type']; state = TASK_EVENTS.get(typ)
    if not state and typ != 'heartbeat': return None
    if old:
        if old['state'] in TERMINAL or event['ts'] < old['event_ts']: return None
        if typ in ('task_started', 'task_queued') and old['state'] in ('working', 'waiting'): return None
        if event['id'] <= old.get('event_id', 0): return None
    elif typ == 'heartbeat': return None
    if typ == 'heartbeat': state = old['state']
    return {'state': state, 'event_ts': event['ts'], 'event_id': event['id'],
            'updated': event['received_at'], 'start_event_id': (old or {}).get('start_event_id', event['id']), 'started': (old or {}).get('started') or event['received_at'],
            'text': event.get('text') or (old or {}).get('text') or '',
            'task_id': event['task_id'], 'attempt_id': event['attempt_id']}

def summarize(connection, tasks, now):
    attempts = {}
    for task in tasks:
        key = task['task_id']
        if key not in attempts or (task.get('started', 0), task.get('start_event_id', 0)) > (attempts[key].get('started', 0), attempts[key].get('start_event_id', 0)):
            attempts[key] = task
    tasks = list(attempts.values())
    active = [t for t in tasks if t['state'] not in TERMINAL]
    heartbeat = (connection or {}).get('heartbeat_at') or 0
    latest = max(tasks, key=lambda t: t.get('updated', 0), default=None)
    stale = [t for t in active if now - t.get('updated', 0) > HEARTBEAT_MS]
    fresh = [t for t in active if t not in stale]
    current = None
    for state in ('working', 'waiting', 'queued'):
        current = next((t for t in fresh if t['state'] == state), None)
        if current: break
    if not connection: state = 'not_connected'; current = None
    elif current: state = current['state']
    elif active: state = 'unknown'; current = max(active, key=lambda t: t.get('updated', 0))
    elif heartbeat and now - heartbeat > HEARTBEAT_MS: state = 'offline'
    elif (connection.get('untracked_work_at') or 0) > max(connection.get('idle_at') or 0, (latest or {}).get('updated', 0)): state = 'unknown'
    elif latest and latest['state'] == 'failed': state = 'failed'; current = latest
    elif not heartbeat: state = 'unknown'
    elif connection.get('protocol_version') != 2: state = 'unknown'
    elif latest or connection.get('idle_at'): state = 'idle'
    else: state = 'unknown'
    updated = max([heartbeat, (connection or {}).get('last_seen') or 0] + [t.get('updated', 0) for t in tasks]) or None
    return {'state': state, 'label': LABELS[state], 'task': {k: current.get(k) for k in ('task_id', 'attempt_id', 'text', 'started', 'updated')} if current else None,
            'active_count': len(active), 'stale_count': len(stale), 'last_update': updated,
            'connection': 'not_connected' if not connection else 'online' if heartbeat and now - heartbeat <= HEARTBEAT_MS else 'offline' if heartbeat else 'unknown',
            'reason': 'Execution updates stopped' if active and not fresh else 'Agent has not reported execution state' if state == 'unknown' else None}

