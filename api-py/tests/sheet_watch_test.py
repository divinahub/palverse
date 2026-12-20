"""Google Sheet watch (sheet_watch.py) on a webhook: set up through the workspace's Drive connection, the first check only keeps
a copy, an unchanged file costs one call, a change becomes one event listing the cells (old → new) and who changed it, errors
are shown and back off. Google is faked. Run: PV_SRV=api-py python api-py/tests/sheet_watch_test.py"""
import asyncio, json, os, sys, types; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import sheet_watch as SWT, webhooks as WH, google_drive as GD

FID = 'sheet_1234567890abcdef'
G = {'modified': '2026-12-09T10:00:00Z', 'values': [['Order', 'Status'], ['A-1', 'pending']], 'calls': 0, 'trashed': False}


class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()


async def token(A, T): return 'tok'
def sheet_info(tok, fid):
    if fid != FID: raise GD.DriveError(404, 'Not found, or not shared with the connected Google account.')
    return {'title': 'Orders', 'url': 'https://docs.google.com/spreadsheets/d/' + FID, 'tabs': [{'title': 'Sheet1'}, {'title': 'Archive'}]}
def file_state(tok, fid):
    G['calls'] += 1
    return {'modifiedTime': G['modified'], 'trashed': G['trashed'], 'name': 'Orders', 'lastModifyingUser': {'displayName': 'Ada', 'emailAddress': 'ada@x.io'}}
def sheet_get(tok, fid, rng): G['calls'] += 1; return {'values': G['values']}
def list_files(tok, q='', folder='', kind='', page_token='', size=25): return {'files': [{'id': FID, 'name': 'Orders', 'modifiedTime': G['modified']}]}
GD.token, GD.sheet_info, GD.sheet_get, GD.list_files, SWT.file_state = token, sheet_info, sheet_get, list_files, file_state


async def main():
    # diff: cells in A1 notation from the range's start, rows added
    d = SWT.diff([['a', 'b'], ['c']], [['a', 'B'], ['c', 'x'], ['n']], 'Sheet1!C3:F9')
    assert d['changed'] == [{'cell': 'D3', 'old': 'b', 'new': 'B'}, {'cell': 'D4', 'old': '', 'new': 'x'}, {'cell': 'C5', 'old': '', 'new': 'n'}]
    assert (d['rows_before'], d['rows_after'], d['tab']) == (2, 3, 'Sheet1') and SWT.col(27) == 'AB'
    assert SWT.file_id(f'https://docs.google.com/spreadsheets/d/{FID}/edit#gid=0') == FID

    A = types.SimpleNamespace(db=AsyncMongoMockClient()['t'], BASE='https://palverse.io', J=Resp, enc_key=lambda s: 'enc:' + s, dec_key=lambda s: s[4:],
                              BOTS=[{'id': 'mia', 'staffList': [{'name': 'Mia'}]}], BOT_T={'mia': 't1'})
    h = await WH.create(A, 't1', 'mia', 'Orders sheet', 'ada@x.io')
    put = lambda o: WH.owner_api(A, f'/webhooks/{h["id"]}/watch', 'PUT', o, 't1', 'mia', 'ada@x.io')
    assert (await put({'sheet': 'not a sheet!'})).status_code == 400
    assert (await put({'sheet': FID, 'range': 'Nope!A1:B2'})).status_code == 400  # unknown tab
    assert (await put({'sheet': FID, 'every_min': 3})).status_code == 400
    r = json.loads((await put({'sheet': f'https://docs.google.com/spreadsheets/d/{FID}/edit', 'every_min': 2})).body)
    assert r['webhook']['watch']['range'] == 'Sheet1' and r['webhook']['watch']['name'] == 'Orders'
    found = json.loads((await WH.owner_api(A, '/webhooks/sheets', 'POST', {'q': 'ord'}, 't1', 'mia', 'x')).body)
    assert found['sheets'][0]['id'] == FID

    hk = lambda: WH.hooks(A).find_one({'id': h['id']})
    due = lambda: WH.hooks(A).update_one({'id': h['id']}, {'$set': {'watch.next_at': 0}})
    await SWT.tick(A)  # first check: keeps a copy, no event
    assert await WH.events(A).count_documents({}) == 0 and (await SWT.snaps(A).find_one({'hook': h['id']}))['values'] == G['values']
    calls = G['calls']
    await SWT.tick(A); assert G['calls'] == calls  # not due yet: no call
    await due(); await SWT.tick(A); assert G['calls'] == calls + 1 and await WH.events(A).count_documents({}) == 0  # unchanged: one cheap call

    G['modified'], G['values'] = '2026-12-09T10:05:00Z', [['Order', 'Status'], ['A-1', 'paid'], ['A-2', 'pending']]
    await due(); await SWT.tick(A)
    ev = await WH.events(A).find_one({})
    body = json.loads(ev['body'])
    assert ev['method'] == 'SHEET' and body['changed_count'] == 3 and body['changes'][0] == {'cell': 'B2', 'old': 'pending', 'new': 'paid'}
    assert body['changed_by']['name'] == 'Ada' and body['rows_before'] == 2 and body['rows_after'] == 3
    head, prev = WH.summary(ev)
    assert 'Orders' in head and '3 cells changed by Ada' in head and 'B2: pending → paid' in prev and '+1 rows' in prev
    assert (await hk())['events'] == 1 and (await hk())['watch']['changed_at']

    G['trashed'], G['modified'] = True, '2026-12-09T10:09:00Z'
    await due(); await SWT.tick(A)
    w = (await hk())['watch']
    assert 'trash' in w['error'] and w['next_at'] > SWT.now_ms() + 25 * 60000  # backs off
    r = json.loads((await WH.owner_api(A, f'/webhooks/{h["id"]}/watch', 'DELETE', {}, 't1', 'mia', 'x')).body)
    assert 'watch' not in r['webhook'] and not await SWT.snaps(A).find_one({'hook': h['id']})

    # Tools → Google Drive → Watch: /watches makes a watch (a webhook record with no URL), off the Webhooks list
    await A.db.staff_wiring.insert_one({'id': 'sw_m', 'tenant_id': 't1', 'staff': 'mia', 'channel': {'type': 'telegram_bot'}, 'brain': {}})
    await A.db.staff_convos.insert_one({'wid': 'sw_m', 'chat_id': '42', 'paired_by': 'ada@x.io', 'last_at': 1})
    G['trashed'] = False
    ow = lambda sub, m, b=None: WH.owner_api(A, sub, m, b or {}, 't1', 'mia', 'ada@x.io')
    # the watch is this agent's own: other agents named in the body are ignored; a prompt makes it act, none makes it post a note
    r = await ow('/watches', 'POST', {'sheet': FID, 'every_min': 5, 'notify_agent': 'zed', 'handler_agent': 'zed', 'prompt': 'Tell me what changed'})
    w = json.loads(r.body)['watch']
    assert r.status_code == 201 and w['watch']['every_min'] == 5 and w['name'] == 'Orders · Sheet1' and w['notify_agent'] is None and w['handler']['agent'] == 'mia'
    w2 = json.loads((await ow(f'/watches/{w["id"]}', 'PUT', {'prompt': ''})).body)['watch']
    assert w2['handler'] is None and w2['notify_agent'] == 'mia'
    w2 = json.loads((await ow(f'/watches/{w["id"]}', 'PUT', {'prompt': 'Summarize it'})).body)['watch']
    assert w2['handler']['agent'] == 'mia' and w2['handler']['prompt'] == 'Summarize it' and w2['notify_agent'] is None
    assert 'url' not in w
    assert [x['id'] for x in json.loads((await ow('/watches', 'GET')).body)['watches']] == [w['id']]
    assert w['id'] not in [x['id'] for x in json.loads((await ow('/webhooks', 'GET')).body)['webhooks']]
    rec = await WH.hooks(A).find_one({'id': w['id']})
    assert rec['source'] == 'sheet' and rec['url_enc'] is None
    assert (await ow('/watches', 'POST', {'sheet': 'missing_1234567890'})).status_code == 400
    assert await WH.hooks(A).count_documents({'source': 'sheet'}) == 1  # a failed watch leaves nothing behind
    d = json.loads((await ow(f'/watches/{w["id"]}', 'GET')).body)
    assert d['watch']['id'] == w['id'] and d['events'] == []
    assert (await ow(f'/watches/{w["id"]}', 'DELETE')).status_code == 200 and not await WH.hooks(A).find_one({'id': w['id']})
    print('sheet_watch_test ok')

asyncio.run(main())
