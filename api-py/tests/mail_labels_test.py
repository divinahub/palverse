"""Gmail labels over IMAP (app.mail_labels): add/remove by name, archive, refused on non-Gmail and for unknown labels; mUTF-7 names.
Fake IMAP, nothing is changed. usage (on the server): docker exec palverse-web python /tmp/mail_labels_test.py (needs /srv on sys.path)"""
import os, re, sys; sys.path.insert(0, '/srv'); sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import app as A

assert A._u7enc('Sales & Marketing') == 'Sales &- Marketing' and A._u7dec('Sales &- Marketing') == 'Sales & Marketing'
assert A._u7dec(A._u7enc('Khách hàng')) == 'Khách hàng' and A._u7enc('Khách') != 'Khách'
assert A._u7enc(A._u7dec('Sales & Marketing')) == 'Sales &- Marketing'  # either form selects the same folder


class FakeGmail:
    def __init__(self, gmail=True):
        self.gmail, self.labels, self.stores, self.selected = gmail, {5: ['\\Inbox', 'Leads']}, [], None
    def capability(self): return ('OK', [b'IMAP4rev1 UNSELECT IDLE' + (b' X-GM-EXT-1' if self.gmail else b'')])
    def list(self):
        return ('OK', [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren) "/" "CS Tickets"', b'(\\HasNoChildren) "/" "Leads"',
                       b'(\\HasNoChildren) "/" "Sales &- Marketing"', b'(\\HasChildren \\Noselect) "/" "GP"', b'(\\HasNoChildren) "/" "GP/Apple Stores"',
                       b'(\\All \\HasNoChildren) "/" "[Gmail]/All Mail"'])
    def select(self, f, readonly=True): self.selected = f; return ('OK', [b'3'])
    def uid(self, cmd, uid, *a):
        n = int(uid)
        if cmd == 'fetch':
            if n not in self.labels: return ('OK', [None])
            enc = ' '.join('"' + A._u7enc(x).replace('\\', '\\\\') + '"' for x in self.labels[n])
            return ('OK', [f'1 (X-GM-LABELS ({enc}) UID {n})'.encode()])
        op, val = a
        names = [A._u7dec(x.replace('\\\\', '\\')) for x in re.findall(r'"((?:[^"\\]|\\.)*)"', val)] or [val.strip('()')]
        self.stores.append((op, names))
        cur = self.labels[n]
        self.labels[n] = cur + [x for x in names if x not in cur] if op.startswith('+') else [x for x in cur if x not in names]
        return ('OK', [b''])
    def logout(self): pass


g = FakeGmail(); A._imap = lambda box: g
r = A.mail_labels({}, 'INBOX', 5, ['cs tickets', 'Sales & Marketing'], ['Leads'], archive=True)
assert r['added'] == ['CS Tickets', 'Sales & Marketing'] and r['removed'] == ['Leads'] and r['archived']
assert r['labels'] == ['CS Tickets', 'Sales & Marketing'] and g.labels[5] == ['CS Tickets', 'Sales & Marketing']  # out of the Inbox, labels kept
assert g.stores[0] == ('+X-GM-LABELS', ['CS Tickets', 'Sales & Marketing']) and g.stores[-1] == ('-X-GM-LABELS', ['\\Inbox'])
assert A.mail_labels({}, 'INBOX', 99, ['Leads']) is None  # not in that folder
for bad in (dict(add=['GP']), dict(add=['Nope']), dict(add=['[Gmail]/All Mail']), dict()):  # parent-only, unknown, system, nothing to do
    try: A.mail_labels({}, 'INBOX', 5, **bad); raise SystemExit('should fail: ' + str(bad))
    except A.MailLabelError as e: assert 'GP/Apple Stores' in str(e) or 'nothing' in str(e), e
A._imap = lambda box: FakeGmail(gmail=False)
try: A.mail_labels({}, 'INBOX', 5, ['Leads']); raise SystemExit('should fail on non-Gmail')
except A.MailLabelError as e: assert 'Gmail' in str(e)
print('mail labels test: OK')
