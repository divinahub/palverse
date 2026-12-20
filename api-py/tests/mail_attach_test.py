"""Email attachments (app.mail_build / mail_attachments): files become real MIME attachments; bad base64, more than 5 files,
more than 8 MB in total and path-like names are refused or cleaned."""
import ast, base64, email.utils, re, unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
WANT = {'mail_addrs', 'mail_build', 'mail_attachments', 'mail_attach'}


def load():
    tree = ast.parse((ROOT / 'app.py').read_text())
    keep = lambda t: getattr(t, 'id', '') in ('MAIL_ADDR', 'MAIL_MAX_RCPT') or (isinstance(t, ast.Tuple) and any(getattr(x, 'id', '') == 'MAIL_ATT_N' for x in t.elts))
    nodes = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in WANT) or (isinstance(n, ast.Assign) and any(keep(t) for t in n.targets))]
    env = {'re': re, '_eu': email.utils, '_s': lambda v, n: str(v or '')[:n], 'mail_clean_html': lambda h: h, 'MAIL_MAX_RCPT': 20}  # set with other names in app.py
    exec(compile(ast.Module(body=nodes, type_ignores=[]), 'app.py', 'exec'), env)
    return env


class MailAttachTest(unittest.TestCase):
    def setUp(self): self.M = load()

    def build(self, att):
        return self.M['mail_build']({'name': 'Max'}, 'max@x.test', {'to': 'dorothy@example.test', 'subject': 'Re: auto renew', 'body': 'Hi Dorothy, see the screenshot.', 'attachments': att})

    def test_attachments_are_added(self):
        png = base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'x' * 100).decode()
        e, rcpt = self.build([{'name': 'tg-1-1.png', 'data': png}, {'name': 'note.pdf', 'data': base64.b64encode(b'%PDF-1.7').decode()}])
        self.assertEqual([(p.get_filename(), p.get_content_type()) for p in e.iter_attachments()], [('tg-1-1.png', 'image/png'), ('note.pdf', 'application/pdf')])
        self.assertEqual(rcpt, ['dorothy@example.test'])
        self.assertTrue(e.get_body(('plain',)).get_content().startswith('Hi Dorothy'))
        self.assertEqual(list(self.build([])[0].iter_attachments()), [])  # none: a plain email as before

    def test_refused(self):
        png = base64.b64encode(b'png').decode()
        for bad in ([{'name': 'a', 'data': 'not base64!!'}], [{'name': 'a', 'data': png}] * 6,
                    [{'name': 'big', 'data': base64.b64encode(b'x' * (8 * 1024 * 1024 + 1)).decode()}], 'x', [{'name': 'a'}]):
            with self.assertRaises(ValueError): self.build(bad)

    def test_names_are_cleaned(self):
        n = self.M['mail_attachments']({'attachments': [{'name': '../../etc/pass\\wd', 'data': base64.b64encode(b'x').decode()}]})[0][0]
        self.assertNotIn('/', n); self.assertNotIn('\\', n)


if __name__ == '__main__':
    unittest.main()
