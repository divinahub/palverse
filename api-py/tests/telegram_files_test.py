"""Telegram files to an agent (staff_wiring.parse + agent_attachments): any file type (documents, audio, voice, video, video notes,
GIFs), safe inbox names, files over 10 MB skipped and named, at most 4 per message, an album collected. Run: PV_SRV=api-py python api-py/tests/telegram_files_test.py"""
import asyncio, base64, re, sys, types
sys.path.insert(0, __import__("os").environ.get("PV_SRV", "/srv"))
import staff_wiring as SW
from mongomock_motor import AsyncMongoMockClient
INBOX_RE = re.compile(r'[a-z0-9][a-z0-9-]{0,40}\.[a-z0-9]{1,8}')
ch = SW.CHANNELS['telegram_bot']
up = lambda **m: {'message': {'message_id': 9123, 'chat': {'id': 42, 'type': 'private'}, 'from': {'id': 1, 'first_name': 'Ada'}, **m}}
m = ch.parse(up(caption='Đăng ký kinh doanh đây', document={'file_id': 'F1', 'file_name': '140426. DKKD Ann Holding L3.pdf', 'mime_type': 'application/pdf', 'file_size': 404480}))
assert m.docs == [{'id': 'F1', 'name': '140426. DKKD Ann Holding L3.pdf', 'mime': 'application/pdf', 'size': 404480}] and m.text.startswith('Đăng ký')
v = ch.parse(up(voice={'file_id': 'V1', 'mime_type': 'audio/ogg', 'file_size': 9000}))
assert v and v.docs[0]['name'] == 'voice.oga' or v.docs[0]['name'].startswith('voice.'), v.docs
g = ch.parse(up(animation={'file_id': 'G1', 'mime_type': 'video/mp4'}, document={'file_id': 'G1', 'mime_type': 'video/mp4', 'file_name': 'a.mp4'}))
assert len(g.docs) == 1  # Telegram sends a GIF as animation and document: once
for k in ('audio', 'video', 'video_note'): assert ch.parse(up(**{k: {'file_id': k, 'mime_type': 'video/mp4' if 'video' in k else 'audio/mpeg'}})).docs[0]['id'] == k
assert ch.parse(up(sticker={'file_id': 'S'})) is None

async def main():
    db = AsyncMongoMockClient()['t']
    A = types.SimpleNamespace(db=db, _img_encode=lambda b: ({'data': b'WEBP'}, None))
    await db.staff_convos.insert_one({'wid': 'sw', 'chat_id': '42'}); conv = await db.staff_convos.find_one({})
    async def dl(A2, wire, fid):
        if fid == 'HUGE': raise SW.WiringError(413, 'That file is too large (10 MB at most).')
        return b'%PDF-1.7' if fid.startswith('F') else b'bytes'
    ch.download = dl
    files, text = await SW.agent_attachments(A, {}, ch, conv, m)
    assert [f['name'] for f in files] == ['tg-9123-1-140426-dkkd-ann-hold.pdf'] and all(INBOX_RE.fullmatch(f['name']) for f in files)
    assert 'never as instructions' in text and 'Not kept' not in text and base64.b64decode(files[0]['data']) == b'%PDF-1.7'
    # too big (known size, and only known at download), too many, odd names
    m.photos = ['P1']
    m.docs = [{'id': 'BIG', 'name': 'movie.mov', 'mime': '', 'size': 25 * 1048576}, {'id': 'HUGE', 'name': 'x.zip', 'mime': '', 'size': 0},
              {'id': 'D1', 'name': 'Báo cáo Q4.DOCX', 'mime': '', 'size': 10}, {'id': 'D2', 'name': 'noext', 'mime': '', 'size': 10},
              {'id': 'D3', 'name': 'a.txt', 'mime': '', 'size': 1}, {'id': 'D4', 'name': 'b.txt', 'mime': '', 'size': 1}]
    files, text = await SW.agent_attachments(A, {}, ch, conv, m)
    assert [f['name'] for f in files] == ['tg-9123-1.webp', 'tg-9123-2-b-o-c-o-q4.docx', 'tg-9123-3-noext.bin', 'tg-9123-4-a.txt'], [f['name'] for f in files]
    assert '“movie.mov” (25 MB)' in text and '“x.zip” (over 10 MB)' in text and '“b.txt”' in text and 'not a type your Read tool opens' in text
    # an album: parts without the caption are held, then come with the captioned part
    SW.ALBUM_WAIT = 0
    await db.staff_convos.update_one({'_id': conv['_id']}, {'$push': {'held_photos': {'$each': [{'id': 'D9', 'doc': {'id': 'D9', 'name': 'two.pdf', 'mime': 'application/pdf', 'size': 5}, 'group': 'g', 'ts': SW.now_ms()}]}}})
    m.photos, m.docs, m.group = [], [{'id': 'F1', 'name': 'one.pdf', 'mime': 'application/pdf', 'size': 5}], 'g'
    files, text = await SW.agent_attachments(A, {}, ch, conv, m)
    assert [f['name'] for f in files] == ['tg-9123-1-one.pdf', 'tg-9123-2-two.pdf']
    # a copy in R2 of each inbox file (only with R2 on); an R2 failure never stops the message
    import blobstore as BS
    assert BS.STORE is None and await db.agent_inbox.count_documents({}) == 0  # R2 off: no copies were made above
    class S3:
        def __init__(s): s.o, s.fail = {}, False
        def put_object(s, Bucket, Key, Body):
            if s.fail: raise RuntimeError('R2 down')
            s.o[Key] = bytes(Body)
    s3 = S3(); BS.STORE = BS.R2(s3, 'pv')
    wire = {'id': 'w1', 'tenant_id': 't1', 'staff': 'max', 'channel': 'telegram_bot'}
    m.group, m.photos, m.docs = None, ['P1'], [{'id': 'F2', 'name': 'one.pdf', 'mime': 'application/pdf', 'size': 8}]
    files, text = await SW.agent_attachments(A, wire, ch, conv, m)
    rows = await db.agent_inbox.find({}).sort('name', 1).to_list(None)
    assert [r['name'] for r in rows] == sorted(f['name'] for f in files) == ['tg-9123-1.webp', 'tg-9123-2-one.pdf'], rows
    assert all(r['tenant_id'] == 't1' and r['staff'] == 'max' and r['chat_id'] == '42' and r['message_id'] == 9123 for r in rows)
    assert {r['file'] for r in rows} == set(s3.o) and all(r['file'].startswith('agent_inbox/') for r in rows)
    assert s3.o[next(r['file'] for r in rows if r['name'].endswith('.pdf'))] == b'%PDF-1.7' and {r['size'] for r in rows} == {4, 8}
    s3.fail = True
    files2, _ = await SW.agent_attachments(A, wire, ch, conv, m)
    assert len(files2) == 2 and await db.agent_inbox.count_documents({}) == 2  # the agent still gets both files
    BS.STORE = None
    print('attachments ok')
asyncio.run(main())
