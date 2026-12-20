"""v106 mail send unit test: mocked SMTP and IMAP, nothing is delivered.
usage (on the server): docker exec palverse-web python /tmp/mail_send_test.py   (copied there; needs /srv on sys.path)"""
import sys; sys.path.insert(0, '/srv')
import app as A
sent, appended, stores = [], [], []
class FakeSMTP:
    def login(self, u, p): assert u and p
    def send_message(self, e, from_addr, to_addrs): sent.append((e, from_addr, to_addrs))
    def quit(self): pass
class FakeIMAP:
    def list(self): return ('OK', [b'(\\HasNoChildren \\Sent) "." INBOX.Sent', b'(\\HasNoChildren \\Drafts) "." INBOX.Drafts', b'(\\HasChildren) "." INBOX'])
    def select(self, f, readonly=True): return ('OK', [b'1'])
    def uid(self, cmd, *a):
        if cmd == 'fetch': return ('OK', [(b'1 (UID 7 BODY[HEADER.FIELDS (MESSAGE-ID REFERENCES)] {60}', b'Message-ID: <orig@x.com>\r\nReferences: <root@x.com>\r\n\r\n'), b')'])
        stores.append(a); return ('OK', [b''])
    def append(self, f, fl, d, raw): appended.append(f); return ('OK', [b''])
    def expunge(self): return ('OK', [b''])
    def logout(self): pass
A.mail_creds = lambda box: ('company@example.org', 'x'); A._imap = lambda box: FakeIMAP()
box = {'file': 'alex', 'address': 'company@example.org', 'name': 'Alex · Strategy', 'imap': 'imap.example.org', 'smtp': 'smtp.example.org', 'agent_send_enabled': False}  # an example mailbox (mail/default.json in production)
r = A.mail_send(box, {'to': 'Bob <bob@example.com>', 'cc': 'c@example.com', 'bcc': 'd@example.com', 'subject': 'Hi', 'body': 'hello', 'html': '<b>hi</b><script>x</script>', 'reply_to_uid': 7, 'draft_uid': 3}, FakeSMTP)
e, frm, to = sent[0]
assert to == ['bob@example.com', 'c@example.com', 'd@example.com'] and frm == 'company@example.org'
assert 'Bcc' not in e and e['In-Reply-To'] == '<orig@x.com>' and e['References'] == '<root@x.com> <orig@x.com>'
assert 'script' not in e.as_string() and r['saved_to_sent'] and appended == ['"INBOX.Sent"'] and r['draft_deleted'] and stores
for bad in [{'to': 'nope'}, {'to': ''}, {'to': ','.join(f'a{i}@x.com' for i in range(21)), 'subject': 's'}, {'to': 'a@x.com'}, {'to': 'a@x.com\r\nBcc: e@evil.com', 'subject': 's'}]:
    try: A.mail_build(box, 'company@example.org', bad); raise SystemExit('should fail: ' + str(bad)[:60])
    except ValueError: pass
print('mail send unit test: OK (1 mocked send, To/Cc/Bcc, reply headers, Sent copy, draft removed, 5 rejects)')
