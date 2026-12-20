import importlib.util
from pathlib import Path
import unittest
spec = importlib.util.spec_from_file_location('staff_status', Path(__file__).parents[1] / 'staff_status.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
NOW = 1_000_000

def event(typ, task='t', attempt='1', ts=NOW, ident=1):
    return {'type': typ, 'task_id': task, 'attempt_id': attempt, 'ts': ts, 'received_at': ts, 'id': ident, 'text': 'Review #34'}

def conn(now=NOW): return {'heartbeat_at': now, 'protocol_version': 2, 'idle_at': now}

class StaffStatusTest(unittest.TestCase):
    def test_legacy_and_connection(self):
        self.assertEqual(m.summarize(None, [], NOW)['state'], 'not_connected')
        self.assertEqual(m.summarize({'last_seen': NOW}, [], NOW)['state'], 'unknown')
        self.assertEqual(m.summarize(conn(), [], NOW)['state'], 'idle')
        self.assertEqual(m.summarize(conn(NOW - 100_000), [], NOW)['state'], 'offline')
        self.assertEqual(m.task_fields({'type': 'task_started'}), {})
        for e in [{'type': 'task_progress'}, {'type': 'task_started', 'task_id': 't'}, {'type': 'task_started', 'task_id': {}, 'attempt_id': '1'}]:
            with self.assertRaises(ValueError): m.task_fields(e)

    def test_state_transitions(self):
        task = m.transition(None, event('task_queued'))
        self.assertEqual(m.summarize(conn(), [task], NOW)['state'], 'queued')
        task = m.transition(task, event('task_started', ts=NOW+1, ident=2))
        self.assertEqual(task['state'], 'working')
        self.assertIsNone(m.transition(task, event('message', ts=NOW+2, ident=3)))
        self.assertIsNone(m.transition(task, event('idle', ts=NOW+2, ident=3)))
        task = m.transition(task, event('task_waiting', ts=NOW+2, ident=3))
        self.assertEqual(m.summarize(conn(), [task], NOW+2)['state'], 'waiting')
        task = m.transition(task, event('task_done', ts=NOW+3, ident=4))
        self.assertEqual(m.summarize(conn(), [task], NOW+3)['state'], 'idle')
        self.assertIsNone(m.transition(task, event('task_started', ts=NOW+4, ident=5)))

    def test_terminal_report_can_arrive_before_start(self):
        task = m.transition(None, event('task_failed'))
        self.assertEqual(task['state'], 'failed')
        self.assertIsNone(m.transition(task, event('task_started', ts=NOW-1, ident=2)))
        self.assertIsNone(m.transition(None, event('heartbeat')))

    def test_long_task_requires_scoped_heartbeat(self):
        task = m.transition(None, event('task_started'))
        self.assertEqual(m.summarize(conn(NOW+100_000), [task], NOW+100_000)['state'], 'unknown')
        for i in range(1, 41): task = m.transition(task, event('heartbeat', ts=NOW+i*25_000, ident=i+1))
        self.assertEqual(m.summarize(conn(NOW+1_000_000), [task], NOW+1_000_000)['state'], 'working')
        self.assertEqual(m.summarize(conn(NOW+1_100_000), [task], NOW+1_100_000)['state'], 'unknown')

    def test_multiple_tasks_and_failures(self):
        a = m.transition(None, event('task_started', task='a'))
        b = m.transition(None, event('task_started', task='b', ident=2))
        a = m.transition(a, event('task_done', task='a', ts=NOW+1, ident=3))
        self.assertEqual(m.summarize(conn(), [a,b], NOW+1)['state'], 'working')
        b = m.transition(b, event('task_failed', task='b', ts=NOW+2, ident=4))
        self.assertEqual(m.summarize(conn(), [a,b], NOW+2)['state'], 'failed')

    def test_delayed_duplicate_and_retry(self):
        old = m.transition(None, event('task_started'))
        self.assertIsNone(m.transition(old, event('task_started', ident=2)))
        self.assertIsNone(m.transition(old, event('task_done', ts=NOW-1, ident=3)))
        new = m.transition(None, event('task_started', attempt='2', ts=NOW+1, ident=4))
        new = m.transition(new, event('task_done', attempt='2', ts=NOW+2, ident=5))
        self.assertEqual(m.summarize(conn(), [old,new], NOW+2)['state'], 'idle')
        # Reconstructing state after a restart does not turn stale work into idle.
        self.assertEqual(m.summarize(conn(NOW+100_000), [dict(old)], NOW+100_000)['state'], 'unknown')

if __name__ == '__main__': unittest.main()
