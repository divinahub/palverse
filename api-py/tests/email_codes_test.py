"""Palverse Cloud email + password accounts confirmed by an emailed code (email_codes.py): sign-up, wrong / used / expired codes,
password reset (also for an email that only has a workspace, e.g. a past Google sign-in), the send limits and the email itself.
No smtp.json: the code goes to the log (and to the response in local development). In-memory Mongo.
Run: PV_SRV=api-py python api-py/tests/email_codes_test.py"""
import asyncio, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from datetime import datetime, timedelta, timezone
from mongomock_motor import AsyncMongoMockClient
import accounts as ACC, email_codes as EC


async def main():
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], SEC='/nonexistent', ORIGINS=('https://palverse.io',), DEV_LOGIN=True)
    await ACC.ensure_indexes(A)
    PW = 'correct horse 42'

    # sign up: weak password and bad email refused before any code
    assert (await EC.signup(A, {'email': 'nope', 'password': PW}, '1.1.1.1'))[0] == 400
    assert (await EC.signup(A, {'email': 'ada@x.io', 'password': 'short'}, '1.1.1.1'))[0] == 400
    c, b = await EC.signup(A, {'email': ' Ada@X.io ', 'password': PW, 'name': ' Ada  Lovelace '}, '1.1.1.1')
    assert c == 200 and b['email'] == 'ada@x.io' and len(b['dev_code']) == 6, b
    code = b['dev_code']
    assert not await ACC.users(A).find_one({'email': 'ada@x.io'}), 'no account before the code is confirmed'
    row = await ACC.tokens(A).find_one({'hash': 'otp:signup:ada@x.io'})
    assert row['code'] != code and code not in str(row) and row['pw'].startswith('scrypt$'), 'only hashes are stored'

    # a second code within a minute is refused (one email a minute per address)
    assert (await EC.signup(A, {'email': 'ada@x.io', 'password': PW}, '1.1.1.1'))[0] == 429

    # wrong code: tries left counted; the right one then works once
    c, b, em = await EC.signup_verify(A, {'email': 'ada@x.io', 'code': '000000' if code != '000000' else '111111'}, '1.1.1.1')
    assert c == 400 and em is None and '4 tries left' in b['error'], b
    c, b, em = await EC.signup_verify(A, {'email': 'ada@x.io', 'code': code}, '1.1.1.1')
    assert c == 200 and em == 'ada@x.io' and b['name'] == 'Ada Lovelace', b
    u = await ACC.users(A).find_one({'email': 'ada@x.io'}); assert u['verified'] and ACC.check_pw(PW, u['pw'])
    assert (await EC.signup_verify(A, {'email': 'ada@x.io', 'code': code}, '1.1.1.1'))[0] == 410, 'a code works once'
    assert (await ACC.sign_in(A, {'email': 'ada@x.io', 'password': PW}, '1.1.1.1'))[0] == 200
    EC._sent.clear()
    assert (await EC.signup(A, {'email': 'ada@x.io', 'password': PW}, '1.1.1.1'))[0] == 409, 'already an account'

    # five wrong codes end the code
    EC._sent.clear(); c, b = await EC.signup(A, {'email': 'bob@x.io', 'password': PW}, '2.2.2.2')
    good = b['dev_code']; bad = '123456' if good != '123456' else '654321'
    for i in range(4): assert (await EC.signup_verify(A, {'email': 'bob@x.io', 'code': bad}, '2.2.2.2'))[0] == 400
    assert (await EC.signup_verify(A, {'email': 'bob@x.io', 'code': bad}, '2.2.2.2'))[0] == 410
    assert (await EC.signup_verify(A, {'email': 'bob@x.io', 'code': good}, '2.2.2.2'))[0] == 410, 'ended after 5 wrong codes'

    # an expired code is refused
    EC._sent.clear(); c, b = await EC.signup(A, {'email': 'cy@x.io', 'password': PW}, '3.3.3.3')
    await ACC.tokens(A).update_one({'hash': 'otp:signup:cy@x.io'}, {'$set': {'expire_at': datetime.now(timezone.utc) - timedelta(seconds=1)}})
    assert (await EC.signup_verify(A, {'email': 'cy@x.io', 'code': b['dev_code']}, '3.3.3.3'))[0] == 410

    # reset: an unknown email gets the same answer and no code; an email with only a workspace (past Google sign-in) gets one
    async def known(e): return e == 'gina@x.io'
    EC._sent.clear()
    c, b = await EC.reset(A, {'email': 'nobody@x.io'}, '4.4.4.4', known)
    assert c == 200 and 'dev_code' not in b and not await ACC.tokens(A).find_one({'hash': 'otp:reset:nobody@x.io'})
    c, b = await EC.reset(A, {'email': 'gina@x.io'}, '4.4.4.4', known); assert c == 200 and b['dev_code']
    assert (await EC.reset_verify(A, {'email': 'gina@x.io', 'code': b['dev_code'], 'password': 'weak'}, '4.4.4.4'))[0] == 400
    c, _, em = await EC.reset_verify(A, {'email': 'gina@x.io', 'code': b['dev_code'], 'password': PW}, '4.4.4.4')
    assert c == 200 and em == 'gina@x.io' and (await ACC.sign_in(A, {'email': 'gina@x.io', 'password': PW}, '4.4.4.4'))[0] == 200

    # per-IP limit: 20 codes an hour
    EC._sent.clear()
    for i in range(20): assert (await EC.signup(A, {'email': f'p{i}@x.io', 'password': PW}, '9.9.9.9'))[0] == 200
    assert (await EC.signup(A, {'email': 'p20@x.io', 'password': PW}, '9.9.9.9'))[0] == 429

    # no dev_code outside local development
    A.DEV_LOGIN = False; EC._sent.clear()
    assert 'dev_code' not in (await EC.signup(A, {'email': 'zed@x.io', 'password': PW}, '5.5.5.5'))[1]

    # the email: Palverse colours, the code and the free workspace (sign-up only)
    subj, text, html = EC.code_email('705334', 'signup', 'https://palverse.io')
    assert subj == 'Your Palverse verification code' and '705334' in text and '705334' in html
    assert 'Expires in 10 minutes' in html and 'Your free workspace' in html and '100 MB storage' in html and 'src="cid:' + EC.LOGO_CID + '"' in html and 'https://palverse.io/brand' not in html, 'the logo travels in the email (Gmail held a version that loaded it from a site)'
    _, _, reset_html = EC.code_email('111222', 'reset', 'https://palverse.io')
    assert 'set a new password' in reset_html and 'Your free workspace' not in reset_html

    # the mail carries the logo as an inline attachment the html points to
    sent = []
    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def login(self, u, p): pass
        def send_message(self, m): sent.append(m)
        def quit(self): pass
    old = EC.smtplib.SMTP_SSL; EC.smtplib.SMTP_SSL = FakeSMTP
    try: EC._smtp_send({'host': 'h', 'user': 'u@x.com', 'password': 'p'}, 'a@b.c', subj, text, html)
    finally: EC.smtplib.SMTP_SSL = old
    parts = {p.get_content_type(): p for p in sent[0].walk()}
    assert set(parts) >= {'multipart/alternative', 'multipart/related', 'text/plain', 'text/html', 'image/png'}, set(parts)
    assert parts['image/png']['Content-ID'] == f'<{EC.LOGO_CID}>' and parts['image/png'].get_content()[:4] == b'\x89PNG'
    print('email_codes_test ok')


asyncio.run(main())
