"""Google Drive for agents (google_drive.py): sign-in link, callback (all three scopes), token refresh and the 7-day Testing expiry,
disconnect revokes, and the agent routes (search, read text, Docs, Sheets). A fake Google, in-memory Mongo, no network.
Run: PV_SRV=api-py python api-py/tests/google_drive_test.py"""
import base64, json, os, sys, types, unittest, urllib.parse; sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
from mongomock_motor import AsyncMongoMockClient
import google_drive as GD
import tool_accounts as TA


class Resp:
    def __init__(s, code, body, headers=None): s.status_code, s.body = code, body if isinstance(body, bytes) else json.dumps(body).encode()


class Req:
    def __init__(s, path='', query=None, data=None): s.query_params, s.data = query or {}, data


def app():
    db = AsyncMongoMockClient()['t']
    async def jbody(req, lim=0): return req.data
    return types.SimpleNamespace(db=db, BASE='https://palverse.io', enc_key=lambda v: 'E:' + v, dec_key=lambda v: v[2:], J=Resp, send=Resp, jbody=jbody,
                                 BOTS=[{'id': 'ann', 'staffList': [{'name': 'Ann'}]}])


def id_token(email):
    return 'h.' + base64.urlsafe_b64encode(json.dumps({'email': email}).encode()).decode().rstrip('=') + '.s'


FULL = 'openid https://www.googleapis.com/auth/userinfo.email ' + ' '.join(s for s in GD.SCOPES.split() if s.startswith('https://'))


class DriveTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.posts, self.calls = [], []
        self.old = (TA.oauth_cfg, TA.token_post, GD.g)
        TA.oauth_cfg = lambda: {'google': {'client_id': 'cid', 'client_secret': 'sec'}}
        def token_post(url, body):
            self.posts.append((url, body))
            if url == GD.REVOKE: return {}
            if body['grant_type'] == 'refresh_token':
                if body['refresh_token'] == 'dead': raise TA.ToolError(400, 'invalid_grant')
                return {'access_token': 'fresh', 'expires_in': 3600}
            return {'access_token': 'a1', 'refresh_token': 'r1', 'expires_in': 3600, 'scope': self.scope, 'id_token': id_token('tester@gmail.com')}
        TA.token_post = token_post
        self.scope = FULL

    def tearDown(self): TA.oauth_cfg, TA.token_post, GD.g = self.old

    async def signed_in(self, A):
        url = await GD.start(A, 'acme', 'owner@acme.io')
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        return q, await GD.callback(A, Req(query={'state': q['state'], 'code': 'c1'}))

    async def test_sign_in_and_status(self):
        A = app()
        q, r = await self.signed_in(A)
        self.assertEqual((q['access_type'], q['prompt'], q['code_challenge_method']), ('offline', 'consent', 'S256'))
        self.assertIn('https://www.googleapis.com/auth/spreadsheets', q['scope']); self.assertEqual(q['redirect_uri'], 'https://palverse.io/api/drive/oauth/callback')
        self.assertEqual(r.status_code, 200); self.assertIn(b'tester@gmail.com', r.body)
        self.assertEqual(self.posts[-1][1]['code_verifier'] and self.posts[-1][1]['grant_type'], 'authorization_code')
        st = await GD.status(A, 'acme')
        self.assertEqual(st['state'], 'connected'); self.assertIn('7 days', st['detail'])
        self.assertTrue(await GD.connected(A, 'acme'))
        again = await GD.callback(A, Req(query={'state': q['state'], 'code': 'c1'}))  # the state is single use
        self.assertEqual(again.status_code, 400)

    async def test_missing_scope_or_denied_or_not_set_up(self):
        A = app(); self.scope = 'openid https://www.googleapis.com/auth/drive'
        _, r = await self.signed_in(A)
        self.assertEqual(r.status_code, 400); self.assertIn(b'documents', r.body)
        self.assertFalse(await GD.connected(A, 'acme'))
        url = await GD.start(A, 'acme', 'o@x'); st = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))['state']
        r = await GD.callback(A, Req(query={'state': st, 'error': 'access_denied'}))
        self.assertIn(b'tester', r.body)
        TA.oauth_cfg = lambda: {}
        with self.assertRaises(GD.DriveError) as e: await GD.start(A, 'acme', 'o@x')
        self.assertEqual(e.exception.code, 503)

    async def test_refresh_expiry_and_disconnect(self):
        A = app(); await self.signed_in(A)
        await GD.acc(A).update_one({'tenant_id': 'acme', 'tool': 'drive'}, {'$set': {'expires': 0}})
        self.assertEqual(await GD.token(A, 'acme'), 'fresh')
        await GD.acc(A).update_one({'tenant_id': 'acme', 'tool': 'drive'}, {'$set': {'expires': 0, 'refresh_enc': 'E:dead'}})
        with self.assertRaises(GD.DriveError) as e: await GD.token(A, 'acme')
        self.assertEqual(e.exception.code, 409); self.assertIn('7 days', str(e.exception))
        st = await GD.status(A, 'acme'); self.assertEqual((st['state'], st.get('expired')), ('not_connected', True))
        self.assertFalse(await GD.connected(A, 'acme'))
        await GD.disconnect(A, 'acme')
        self.assertEqual(self.posts[-1][0], GD.REVOKE); self.assertIsNone(await GD.acc(A).find_one({'tool': 'drive'}))
        with self.assertRaises(GD.DriveError): await GD.token(A, 'acme')

    async def test_agent_routes(self):
        A = app(); await self.signed_in(A)
        def g(method, url, token, body=None, raw=None, ctype=None, want_bytes=False, limit=0):
            self.calls.append((method, url, token, body))
            if '/files?' in url and method == 'GET': return {'files': [{'id': 'f' * 20, 'name': "Q3 plan", 'mimeType': GD.DOC, 'secret': 1}], 'nextPageToken': 'n2'}
            if '/export?mimeType=text%2Fplain' in url: return b'Hello doc'
            if url.startswith(GD.DRIVE + '/') and '?fields=' in url:
                fid = url.split('/files/')[1].split('?')[0]
                return {'id': fid, 'name': 'Bin' if fid.startswith('b') else 'Q3 plan', 'mimeType': 'image/png' if fid.startswith('b') else GD.DOC, 'parents': ['p1']}
            if url.startswith(GD.DRIVE + '?') and method == 'POST': return {'id': 'n' * 20, 'name': body['name'], 'mimeType': body['mimeType']}
            if ':batchUpdate' in url: return {'replies': [{'replaceAllText': {'occurrencesChanged': 3}}]}
            if '/values/' in url: return {'range': 'Sheet1!A1:B2', 'values': [['a', 1]]}
            return {}
        GD.g = g
        r = await GD.agent_api(A, Req(query={'q': "Q3's", 'type': 'doc'}), '/api/drive/files', 'GET', 'acme')
        d = json.loads(r.body)
        self.assertEqual(d['next_page'], 'n2'); self.assertNotIn('secret', d['files'][0])
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.calls[-1][1]).query))['q']
        self.assertIn("name contains 'Q3\\'s'", q); self.assertIn(f"mimeType = '{GD.DOC}'", q); self.assertIn('trashed = false', q)
        self.assertEqual(self.calls[-1][2], 'a1')  # the workspace's access token
        r = await GD.agent_api(A, Req(), '/api/drive/files/' + 'f' * 20 + '/text', 'GET', 'acme')
        self.assertEqual(json.loads(r.body)['text'], 'Hello doc')
        r = await GD.agent_api(A, Req(), '/api/drive/files/' + 'b' * 20 + '/text', 'GET', 'acme')
        self.assertEqual(r.status_code, 415)
        r = await GD.agent_api(A, Req(data={'title': 'Notes', 'text': 'Hi'}), '/api/drive/docs', 'POST', 'acme')
        self.assertEqual(r.status_code, 201); self.assertEqual(self.calls[-3][3]['mimeType'], GD.DOC)
        r = await GD.agent_api(A, Req(data={'find': 'a', 'replace': 'b'}), '/api/drive/docs/' + 'f' * 20 + '/replace', 'POST', 'acme')
        self.assertEqual(json.loads(r.body), {'replaced': 3})
        r = await GD.agent_api(A, Req(data={'range': 'Sheet1!A1', 'values': [['x', 2, None]]}), '/api/drive/sheets/' + 's' * 20 + '/values', 'PUT', 'acme')
        self.assertEqual(r.status_code, 200); self.assertTrue(any('valueInputOption=USER_ENTERED' in c[1] for c in self.calls[-3:]))
        self.assertEqual((await A.db.drive_sheet_log.find_one({}))['what'], ['Write: Sheet1!A1 (3 cells)'])  # value writes are logged too
        r = await GD.agent_api(A, Req(data={'range': 'A1', 'values': 'nope'}), '/api/drive/sheets/' + 's' * 20 + '/append', 'POST', 'acme')
        self.assertEqual(r.status_code, 400)
        r = await GD.agent_api(A, Req(data={'move_to': 'p2'}), '/api/drive/files/' + 'f' * 20, 'PATCH', 'acme')
        self.assertIn('addParents=p2', self.calls[-1][1]); self.assertIn('removeParents=p1', self.calls[-1][1])
        self.assertEqual((await GD.agent_api(A, Req(), '/api/drive/files/bad id!', 'GET', 'acme')).status_code, 400)
        self.assertEqual((await GD.agent_api(A, Req(), '/api/drive/nothing', 'GET', 'acme')).status_code, 404)
        self.assertEqual((await GD.agent_api(A, Req(), '/api/drive/files', 'GET', 'other')).status_code, 409)  # not connected


    async def test_sheet_batch(self):
        """sheet-batch: A1 text and tab names become Google's grid form; safe requests run at once; risky ones wait for Approve
        in the chat and run on the tap; protected ranges are refused; everything is logged."""
        A = app(); await self.signed_in(A)
        SID, batches = 's' * 20, []
        def g(method, url, token, body=None, raw=None, ctype=None, want_bytes=False, limit=0):
            if url.startswith(f'{GD.SHEETS}/{SID}?fields='):
                return {'properties': {'title': 'Orders'}, 'spreadsheetUrl': 'https://docs.google.com/x',
                        'sheets': [{'properties': {'sheetId': 0, 'title': 'Sheet1', 'gridProperties': {'rowCount': 100}}},
                                   {'properties': {'sheetId': 77, 'title': 'Đơn hàng'}}]}
            if url.endswith(':batchUpdate'): batches.append(body['requests']); return {'replies': [{} for _ in body['requests']]}
            return {}
        GD.g = g
        asked = []
        import staff_wiring as SW
        old_ask = SW.ask_approval
        async def ask(A_, wid, chat_id, text, aid, kind='mail'): asked.append((wid, chat_id, text, aid, kind)); return True
        SW.ask_approval = ask
        try:
            chat = {'wid': 'sw_1', 'chat_id': '42', 'by': 'Kenny', 'role': 'owner'}
            call = lambda data: GD.agent_api(A, Req(data=data), f'/api/drive/sheets/{SID}/batch', 'POST', 'acme', 'ann', chat)
            yellow = {'red': 1, 'green': 0.95, 'blue': 0.4}
            safe = [{'repeatCell': {'range': 'Sheet1!A5:F5', 'cell': {'userEnteredFormat': {'backgroundColor': yellow}}, 'fields': 'userEnteredFormat.backgroundColor'}},
                    {'insertDimension': {'range': 'Đơn hàng!10:11', 'inheritFromBefore': True}},
                    {'updateSheetProperties': {'properties': {'sheetId': 'sheet1', 'gridProperties': {'frozenRowCount': 1}}, 'fields': 'gridProperties.frozenRowCount'}},
                    {'updateBorders': {'range': 'B:D', 'top': {'style': 'SOLID'}}}]
            r = await call({'requests': safe}); d = json.loads(r.body)
            self.assertEqual(r.status_code, 200, d); self.assertTrue(d['done'])
            sent = batches[-1]
            self.assertEqual(sent[0]['repeatCell']['range'], {'sheetId': 0, 'startColumnIndex': 0, 'endColumnIndex': 6, 'startRowIndex': 4, 'endRowIndex': 5})
            self.assertEqual(sent[1]['insertDimension']['range'], {'sheetId': 77, 'dimension': 'ROWS', 'startIndex': 9, 'endIndex': 11})
            self.assertEqual(sent[2]['updateSheetProperties']['properties']['sheetId'], 0)
            self.assertEqual(sent[3]['updateBorders']['range'], {'sheetId': 0, 'startColumnIndex': 1, 'endColumnIndex': 4})  # cells only: the first tab
            self.assertEqual(asked, [])
            # copying only formatting (K16 -> K17) runs at once; copying values waits for Approve
            fmt = {'copyPaste': {'source': 'Sheet1!A10:F20', 'destination': 'Sheet1!A30:F40', 'pasteType': 'PASTE_FORMAT'}}
            r = await call({'requests': [fmt]}); self.assertEqual(r.status_code, 200); self.assertEqual(asked, [])
            self.assertEqual(batches[-1][0]['copyPaste']['destination'], {'sheetId': 0, 'startColumnIndex': 0, 'endColumnIndex': 6, 'startRowIndex': 29, 'endRowIndex': 40})
            self.assertEqual(GD.kind_of({'copyPaste': {**fmt['copyPaste'], 'pasteType': 'PASTE_NORMAL'}})[1], 'risky')
            self.assertEqual(GD.kind_of({'pasteData': {'data': 'a', 'type': 'PASTE_FORMAT'}})[1], 'ok')
            # risky: deleting rows / overwriting values waits for Approve; nothing reaches Google yet
            n = len(batches)
            risky = [{'deleteDimension': {'range': 'Sheet1!5:7'}}, {'repeatCell': {'range': 'Sheet1!A1', 'cell': {'userEnteredValue': {'stringValue': 'x'}}, 'fields': 'userEnteredValue'}}] + safe[:1]
            self.assertEqual((await call({'requests': risky})).status_code, 400)  # no summary
            r = await call({'requests': risky, 'summary': 'Delete rows 5-7 (cancelled orders)'}); d = json.loads(r.body)
            self.assertEqual(r.status_code, 202, d); self.assertTrue(d['pending']); self.assertEqual(len(batches), n)
            self.assertEqual(d['risky'], ['Delete rows/columns: Sheet1!5:7', 'Overwrite cell values: Sheet1!A1'])
            wid, chat_id, text, aid, kind = asked[-1]
            self.assertEqual((wid, chat_id, kind), ('sw_1', '42', 'sheet')); self.assertIn('Ann wants to change', text); self.assertIn('cancelled orders', text)
            self.assertIn('Also 1 other change', text)
            self.assertEqual((await A.db.drive_sheet_log.find_one({'approval': aid}))['status'], 'waiting')
            # Approve runs it (once); Reject on another leaves the sheet alone
            self.assertIn('Approved by Kenny and applied', await GD.sheet_approval_tap(A, 'acme', 'ann', aid, True, 'Kenny'))
            self.assertEqual(batches[-1][0]['deleteDimension']['range'], {'sheetId': 0, 'dimension': 'ROWS', 'startIndex': 4, 'endIndex': 7})
            self.assertIn('already handled', await GD.sheet_approval_tap(A, 'acme', 'ann', aid, True, 'Kenny'))
            self.assertEqual(len(batches), n + 1)
            await call({'requests': [{'deleteSheet': {'sheetId': 'Đơn hàng'}}], 'summary': 'Delete the tab Đơn hàng'})
            aid2 = asked[-1][3]
            self.assertIn('Rejected', await GD.sheet_approval_tap(A, 'acme', 'ann', aid2, False, 'Kenny')); self.assertEqual(len(batches), n + 1)
            self.assertIn('already handled', await GD.sheet_approval_tap(A, 'other', 'ann', aid, True, 'X'))  # another workspace
            # no chat to approve in -> refused; protected ranges -> refused; bad input -> 400
            r = await GD.agent_api(A, Req(data={'requests': risky, 'summary': 'Delete rows 5-7 please'}), f'/api/drive/sheets/{SID}/batch', 'POST', 'acme', 'ann', None)
            self.assertEqual(r.status_code, 409)
            self.assertEqual((await call({'requests': [{'deleteProtectedRange': {'protectedRangeId': 1}}]})).status_code, 403)
            for bad in ([], [{'a': {}, 'b': {}}], [{'repeatCell': {'range': 'Nope!A1', 'fields': 'userEnteredFormat'}}], [{'deleteDimension': {'range': 'Sheet1!A1:B2'}}]):
                self.assertEqual((await call({'requests': bad, 'summary': 'some summary here'})).status_code, 400, bad)
            log = await GD.owner_log(A, 'acme')
            self.assertEqual({x['status'] for x in log}, {'done', 'rejected'}); self.assertEqual(log[0]['agent'], 'Ann'); self.assertEqual(log[0]['by'], 'Kenny')
        finally: SW.ask_approval = old_ask


    async def test_sheet_style(self):
        """sheet-style: Google's grid data summarized; same-looking cells share one line, rows with the same pattern one block."""
        A = app(); await self.signed_in(A)
        pink, hdr = {'red': 0.957, 'green': 0.8, 'blue': 0.8}, {'textFormat': {'bold': True}, 'horizontalAlignment': 'CENTER', 'backgroundColor': {'red': 1, 'green': 1, 'blue': 1}}
        money = {'numberFormat': {'type': 'NUMBER', 'pattern': '#,##0'}, 'horizontalAlignment': 'RIGHT', 'borders': {'bottom': {'style': 'SOLID'}, 'top': {'style': 'NONE'}}}
        plain = {'backgroundColor': {'red': 1, 'green': 1, 'blue': 1}, 'textFormat': {'foregroundColor': {}, 'fontSize': 10}}
        cells = lambda *fs: {'values': [{'effectiveFormat': f} for f in fs]}
        seen = []
        def g(method, url, token, body=None, raw=None, ctype=None, want_bytes=False, limit=0):
            seen.append(url)
            return {'sheets': [{'properties': {'sheetId': 0, 'title': 'Sheet1', 'gridProperties': {'frozenRowCount': 1}},
                                'merges': [{'sheetId': 0, 'startRowIndex': 0, 'endRowIndex': 1, 'startColumnIndex': 47, 'endColumnIndex': 51},
                                           {'sheetId': 0, 'startRowIndex': 900, 'endRowIndex': 901, 'startColumnIndex': 0, 'endColumnIndex': 2}],
                                'conditionalFormats': [{'ranges': [{'sheetId': 0, 'startRowIndex': 1, 'endRowIndex': 360, 'startColumnIndex': 50, 'endColumnIndex': 51}],
                                                        'booleanRule': {'condition': {'type': 'BLANK'}, 'format': {'backgroundColor': pink}}}],
                                'data': [{'startRow': 0, 'startColumn': 47,
                                          'rowMetadata': [{'pixelSize': 21}, {'pixelSize': 21}, {'pixelSize': 21, 'hiddenByUser': True}, {'pixelSize': 21}],
                                          'columnMetadata': [{'pixelSize': 100}, {'pixelSize': 100}, {'pixelSize': 140}, {'pixelSize': 100}],
                                          'rowData': [cells(hdr, hdr, hdr, hdr),
                                                      cells(plain, money, money, {**money, 'backgroundColor': pink}),
                                                      cells(plain, money, money, {**money, 'backgroundColor': pink}),
                                                      cells(plain, money, money, {**money, 'backgroundColor': pink})]}]}]}
        GD.g = g
        r = await GD.agent_api(A, Req(query={'range': 'Sheet1!AV1:AY4'}), '/api/drive/sheets/' + 's' * 20 + '/style', 'GET', 'acme')
        d = json.loads(r.body)
        self.assertEqual(r.status_code, 200, d)
        self.assertIn('includeGridData=true', seen[-1]); self.assertIn('effectiveFormat', urllib.parse.unquote(seen[-1]))
        self.assertEqual(d['styles'], ['AV1:AY1  bold · center',
                                       'AW2:AX4  right · number "#,##0" · border bottom',
                                       'AY2:AY4  bg #F4CCCC · right · number "#,##0" · border bottom'])
        self.assertEqual(d['merged'], ['Sheet1!AV1:AY1'])  # the merge far below is left out
        self.assertEqual(d['rules'], ['Sheet1!AY2:AY360: when blank -> bg #F4CCCC'])
        self.assertEqual(d['hidden_rows'], ['3']); self.assertEqual(d['frozen'], {'rows': 1, 'columns': 0})
        self.assertEqual(d['column_widths_px'], 'AV:100 AW:100 AX:140 AY:100')
        self.assertEqual((await GD.agent_api(A, Req(), '/api/drive/sheets/' + 's' * 20 + '/style', 'GET', 'acme')).status_code, 400)  # no range


if __name__ == '__main__':
    unittest.main()
