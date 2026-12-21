"""Remote Chrome's native input: clicks, typed text and keys become WebDriver actions; anything else is refused.
The desktop agent keeps its own copy of the same table, so both are checked to match."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parents[3] / 'desktop-agent'))
import remote_agents as RA


class ChromeInputTest(unittest.TestCase):
    def test_click_type_key(self):
        (click,) = RA.input_actions({'kind': 'click', 'x': 494, 'y': 232})
        self.assertEqual(click['actions'][0], {'type': 'pointerMove', 'duration': 0, 'origin': 'viewport', 'x': 494, 'y': 232})
        self.assertEqual([a['type'] for a in click['actions'][1:]], ['pointerDown', 'pointerUp'])
        (typed,) = RA.input_actions({'kind': 'type', 'text': 'ab'})
        self.assertEqual([a['value'] for a in typed['actions']], ['a', 'a', 'b', 'b'])
        (enter,) = RA.input_actions({'kind': 'key', 'key': 'Enter'})
        self.assertEqual(enter['actions'][0], {'type': 'keyDown', 'value': '\ue007'})

    def test_refused(self):
        for o in ({'kind': 'click', 'x': -1, 'y': 0}, {'kind': 'click', 'x': True, 'y': 1}, {'kind': 'click', 'x': '1', 'y': 1},
                  {'kind': 'type', 'text': ''}, {'kind': 'type', 'text': 'x' * 2001}, {'kind': 'key', 'key': 'F13'},
                  {'kind': 'drag'}, None):
            with self.assertRaises(ValueError, msg=o): RA.input_actions(o)

    def test_desktop_agent_matches(self):
        src = (Path(__file__).parents[3] / 'desktop-agent' / 'palverse_agent.py').read_text(encoding='utf-8')
        ns = {}
        start = src.index('INPUT_KEYS = {'); end = src.index('def local_chrome(')
        exec(src[start:end], ns)
        self.assertEqual(ns['INPUT_KEYS'], RA.INPUT_KEYS)
        for o in ({'kind': 'click', 'x': 1, 'y': 2}, {'kind': 'type', 'text': 'hi'}, {'kind': 'key', 'key': 'Tab'}):
            self.assertEqual(ns['input_actions'](o), RA.input_actions(o))


if __name__ == '__main__':
    unittest.main()
