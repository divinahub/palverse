"""accounts: first-run setup with the setup token, email + password sign-in (rate-limited), invite links, password change.
In-memory Mongo. Run: PV_SRV=api-py python api-py/tests/accounts_test.py"""
import asyncio, os, sys, types
sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
os.environ['PV_SETUP_TOKEN'] = 'setup-token-123'
import accounts as ACC
from mongomock_motor import AsyncMongoMockClient


async def main():
    made = []
    async def setup_workspaces(owner, ws, name='', agent=''): made.append((owner, ws, name) + ((agent,) if agent else ()))
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], OWNER_EMAIL=None, ORIGINS=('https://team.example.com',), setup_workspaces=setup_workspaces)
    await ACC.ensure_indexes(A)

    # Each Mac session is independently revocable. A password change clears every device.
    login = dict(email='mac@example.org', password='testing only 123', desktop='chat')
    await ACC.set_password(A, login['email'], login['password'])
    async def desktop():
        code, body, _ = await ACC.sign_in(A, login, '127.0.0.1')
        assert code == 200
        return 'Bearer ' + body['chat_token']
    one, two = await desktop(), await desktop()
    assert one != two and await ACC.chat_session(A, one) == login['email']
    assert one[7:] not in str(await ACC.users(A).find_one({'email': login['email']}))
    await ACC.chat_session(A, one, revoke=True)
    assert not await ACC.chat_session(A, one) and await ACC.chat_session(A, two)
    await ACC.set_password(A, login['email'], 'another password 456')
    assert not await ACC.chat_session(A, two)
    await ACC.users(A).delete_one({'email': login['email']})

    # passwords: scrypt, never stored as given; weak ones refused
    h = ACC.hash_pw('correct horse battery'); assert h.startswith('scrypt$') and 'correct' not in h
    assert ACC.check_pw('correct horse battery', h) and not ACC.check_pw('wrong one here', h) and not ACC.check_pw('x', 'junk')
    assert ACC.pw_problem('short') and ACC.pw_problem('aaaaaaaaaaaa') and ACC.pw_problem(None) and not ACC.pw_problem('correct horse battery')

    # first-run setup: the token from install.sh, then email, password, workspace
    good = {'token': 'setup-token-123', 'email': 'Ada@Example.com', 'password': 'correct horse battery', 'workspace': 'Acme Ltd', 'name': 'Ada', 'agent': ' Mia '}
    assert (await ACC.complete_setup(A, good | {'token': 'nope'}, '1.1.1.1'))[0] == 403
    assert (await ACC.complete_setup(A, good | {'password': 'short'}, '1.1.1.1'))[0] == 400
    assert (await ACC.complete_setup(A, good | {'workspace': ''}, '1.1.1.1'))[0] == 400
    code, body, em = await ACC.complete_setup(A, good, '1.1.1.2')
    assert code == 201 and em == 'ada@example.com' and A.OWNER_EMAIL == 'ada@example.com' and made == [('ada@example.com', 'Acme Ltd', 'Ada', 'Mia')]
    assert (await A.db.system_settings.find_one({'_id': 'owner'}))['email'] == 'ada@example.com'
    assert (await ACC.complete_setup(A, good, '1.1.1.3'))[0] == 409  # only once
    A.OWNER_EMAIL = None; assert await ACC.load_owner(A) == 'ada@example.com'  # after a restart it comes from the database
    A.OWNER_EMAIL = 'ada@example.com'

    # sign-in: the right password works; wrong ones are limited per email and per IP
    assert (await ACC.sign_in(A, {'email': 'ada@example.com', 'password': 'correct horse battery'}, '2.2.2.2'))[2] == 'ada@example.com'
    assert (await ACC.sign_in(A, {'email': 'ada@example.com', 'password': 'nope nope nope'}, '2.2.2.2'))[0] == 401
    assert (await ACC.sign_in(A, {'email': 'nobody@example.com', 'password': 'whatever12345'}, '2.2.2.2'))[0] == 401
    for _ in range(8): await ACC.sign_in(A, {'email': 'ada@example.com', 'password': 'wrong wrong 1'}, '3.3.3.%d' % _)
    assert (await ACC.sign_in(A, {'email': 'ada@example.com', 'password': 'correct horse battery'}, '4.4.4.4'))[0] == 429  # this email: wait
    ACC._tries.clear()

    # invites: a one-time link to set a password; a weak password does not use it up; used once
    link = await ACC.invite_link(A, 'bob@example.com', 'ada@example.com'); tok = link.split('invite=')[1]
    assert link.startswith('https://team.example.com/setup?invite=') and (await ACC.invite_info(A, tok)) == {'email': 'bob@example.com'}
    assert (await ACC.redeem(A, {'invite': tok, 'password': 'short'}, '5.5.5.5'))[0] == 400
    code, _, em = await ACC.redeem(A, {'invite': tok, 'password': 'bobs good password'}, '5.5.5.5'); assert code == 200 and em == 'bob@example.com'
    assert (await ACC.redeem(A, {'invite': tok, 'password': 'bobs good password'}, '5.5.5.5'))[0] == 410
    assert await ACC.invite_info(A, tok) is None
    assert (await ACC.sign_in(A, {'email': 'bob@example.com', 'password': 'bobs good password'}, '6.6.6.6'))[2] == 'bob@example.com'

    # change password: needs the current one
    assert (await ACC.change_password(A, 'bob@example.com', {'current': 'wrong', 'password': 'a new long password'}))[0] == 403
    assert (await ACC.change_password(A, 'bob@example.com', {'current': 'bobs good password', 'password': 'a new long password'}))[0] == 200
    assert (await ACC.sign_in(A, {'email': 'bob@example.com', 'password': 'a new long password'}, '7.7.7.7'))[2] == 'bob@example.com'
    print('accounts_test ok')

asyncio.run(main())
