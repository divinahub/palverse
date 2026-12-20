"""Chat @staff reference files: validation only (no Mongo or credentials)."""
import ast
import base64
import posixpath
import re
import unittest
from pathlib import Path

src = (Path(__file__).parents[1] / 'app.py').read_text()
tree = ast.parse(src)
want = {'parse_files', '_s'}
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in want]
consts = [n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, (ast.Name, ast.Tuple)) and
          {getattr(x, 'id', None) for x in (t.elts if isinstance(t, ast.Tuple) else [t])} & {'FILE_MAX_N', 'CHAT_FILE_N', 'FILE_TYPE'} for t in n.targets)]
scope = {'re': re, 'posixpath': posixpath, 'base64': base64}
exec(compile(ast.Module(body=consts + nodes, type_ignores=[]), 'app.py', 'exec'), scope)
parse, N, EXT = scope['parse_files'], scope['CHAT_FILE_N'], scope['CHAT_FILE_EXT']


def f(name, text):
    return {'name': name, 'data': base64.b64encode(text.encode() if isinstance(text, str) else text).decode()}


class ChatFilesTest(unittest.TestCase):
    def test_accepts_five_text_md_html(self):
        enc, err = parse({'files': [f('a.txt', 'a'), f('b.md', '# b'), f('c.html', '<p>c</p>'), f('d.htm', 'd'), f('e.MD', 'e')]}, N, EXT)
        self.assertIsNone(err)
        self.assertEqual([x[2] for x in enc], ['text/plain', 'text/markdown', 'text/html', 'text/html', 'text/markdown'])

    def test_limits(self):
        self.assertIn('max 5', parse({'files': [f(f'{i}.txt', 'x') for i in range(6)]}, N, EXT)[1])
        self.assertIn('only', parse({'files': [f('a.js', 'x')]}, N, EXT)[1])
        self.assertIn('200KB', parse({'files': [f('a.txt', 'x' * (200 * 1024 + 1))]}, N, EXT)[1])
        self.assertIn('UTF-8', parse({'files': [f('a.txt', b'\xff\xfe')]}, N, EXT)[1])
        self.assertIn('binary', parse({'files': [f('a.txt', b'a\x00b')]}, N, EXT)[1])

    def test_issue_defaults_unchanged(self):
        self.assertIn('only', parse({'files': [f('a.html', 'x')]})[1])
        self.assertIn('max 3', parse({'files': [f(f'{i}.txt', 'x') for i in range(4)]})[1])

    def test_name_is_sanitized(self):
        enc, err = parse({'files': [f('../../etc/<x>.md', 'x')]}, N, EXT)
        self.assertIsNone(err); self.assertEqual(enc[0][0], '_x_.md')


if __name__ == '__main__':
    unittest.main()
