"""the ☰ menu -> Connectors (composio.catalog): the groups of apps, each found in Composio's toolkit list (by slug, else by
name), with this workspace's connections; an app Composio does not have is unavailable, built-in ones are marked. Composio faked."""
import asyncio, os, sys, types
sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
import composio as CP
from mongomock_motor import AsyncMongoMockClient

TK = {'gmail': {'slug': 'gmail', 'name': 'Gmail', 'meta': {'logo': 'https://logos.test/gmail.png'}, 'deprecated': {'toolkitId': 'x'}},  # an object: still live
      'slack': {'slug': 'slack', 'name': 'Slack'}, 'old_box': {'slug': 'box', 'name': 'Box', 'deprecated': True},
      'msteams_v2': {'slug': 'msteams_v2', 'name': 'Microsoft Teams'}}


async def main():
    seen = []
    async def call(key, method, path, body=None, query=None):
        seen.append((method, path, dict(query or {})))
        if path.startswith('/toolkits/'):
            x = TK.get(path.split('/')[-1])
            if not x or path.split('/')[-1] == 'old_box': raise CP.ComposioError(404, 'Composio: Toolkit not found')
            return x
        if path == '/toolkits': return {'items': [x for x in TK.values() if CP.norm(x['name']) == CP.norm(query['search'])]}  # search by name
        if path == '/connected_accounts': return {'items': [{'id': 'ca_1', 'toolkit': {'slug': 'gmail'}, 'status': 'ACTIVE'}]}
        raise AssertionError(path)
    CP.call = call
    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], dec_key=lambda e: 'key-' + e)
    g0 = {x['group']: {a['name']: a for a in x['apps']} for x in await CP.catalog(A, 't1')}  # no key yet: the groups, built-ins only
    assert g0['Email']['Gmail']['slug'] is None and g0['Email']['Mailbox (IMAP/SMTP)']['builtin'] == 'email' and g0['Social media']['Buffer']['builtin'] == 'buffer'
    assert not [q for q in seen]  # Composio is not called without a key
    await A.db.tool_accounts.insert_one({'tenant_id': 't1', 'tool': 'composio', 'key_enc': 'abcdefgh123', 'hint': '…h123'})
    g = {x['group']: {a['name']: a for a in x['apps']} for x in await CP.catalog(A, 't1')}
    assert list(g)[:3] == ['Email', 'Files', 'Office'] and len(g) == 10
    assert g['Email']['Gmail'] == {'name': 'Gmail', 'slug': 'gmail', 'logo': 'https://logos.test/gmail.png', 'builtin': None, 'status': 'ACTIVE', 'account': 'ca_1'}
    assert g['Communication']['Slack']['slug'] == 'slack' and g['Communication']['Slack']['status'] == ''
    assert g['Communication']['Microsoft Teams']['slug'] == 'msteams_v2'  # not by its usual slugs: found by a search on its name
    assert g['Files']['Box']['slug'] is None  # deprecated: unavailable
    assert g['Files']['Dropbox']['slug'] is None  # Composio does not have it here: unavailable
    assert g['Communication']['Telegram']['builtin'] == 'telegram' and g['Knowledge']['Airtable']['builtin'] == 'airtable'
    n = sum(1 for m, p, q in seen if p.startswith('/toolkits')); await CP.catalog(A, 't1')
    assert n and sum(1 for m, p, q in seen if p.startswith('/toolkits')) == n  # the lookups are kept for an hour
    print('composio catalog OK')

asyncio.run(main())
