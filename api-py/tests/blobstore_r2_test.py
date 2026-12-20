"""blobstore on Cloudflare R2 (docs/storage-migration.md), against a fake S3 client: new files go to the bucket, reads, sizes and
deletes fall back to the local folder, sweep pages through the bucket, public files redirect to a signed link, disk usage uses
row sizes, and (when the migrations folder is present) deploy/migrations/mig_r2.py copies local files and fills sizes.
Run: PV_SRV=api-py python api-py/tests/blobstore_r2_test.py   (needs motor, mongomock_motor, fastapi as in the API image)"""
import asyncio, json, os, sys, tempfile, types
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
os.environ['PV_FILES_DIR'] = tempfile.mkdtemp(prefix='pv-files-r2-')
os.environ['PV_R2_CONFIG'] = str(Path(tempfile.mkdtemp()) / 'r2.json')  # none: local disk until the test switches R2 on
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parents[2] / 'deploy' / 'migrations')]
import blobstore as BS  # noqa: E402
import public_files as PF  # noqa: E402
import resource_limits as RL  # noqa: E402
try: import mig_r2  # noqa: E402  (deploy/migrations: kept with the operator's deploy files)
except ImportError: mig_r2 = None
import mongomock  # noqa: E402
from mongomock_motor import AsyncMongoMockClient  # noqa: E402


class ClientError(Exception):
    def __init__(s, code): super().__init__(code); s.response = {'Error': {'Code': code}}


class Body:
    def __init__(s, d): s.d = d
    def read(s): return s.d


class FakeS3:
    """The boto3 S3 calls blobstore makes; list pages hold 2 keys so paging is exercised."""
    def __init__(s): s.o, s.deny = {}, False
    def put_object(s, Bucket, Key, Body): s.o[Key] = (bytes(Body), datetime.now(timezone.utc))
    def get_object(s, Bucket, Key):
        if s.deny: raise ClientError('AccessDenied')
        if Key not in s.o: raise ClientError('NoSuchKey')
        return {'Body': Body(s.o[Key][0])}
    def head_object(s, Bucket, Key):
        if Key not in s.o: raise ClientError('404')
        return {'ContentLength': len(s.o[Key][0])}
    def delete_object(s, Bucket, Key): s.o.pop(Key, None)
    def list_objects_v2(s, Bucket, Prefix, ContinuationToken=None):
        keys = sorted(k for k in s.o if k.startswith(Prefix)); i = int(ContinuationToken or 0)
        return {'Contents': [{'Key': k, 'LastModified': s.o[k][1]} for k in keys[i:i + 2]], 'IsTruncated': i + 2 < len(keys),
                'NextContinuationToken': str(i + 2)}
    def generate_presigned_url(s, op, ExpiresIn, Params):
        assert op == 'get_object' and Params['Bucket'] == 'pv'
        return f'https://acc.r2.cloudflarestorage.com/pv/{Params["Key"]}?ct={Params["ResponseContentType"]}&cd={Params["ResponseContentDisposition"]}&ttl={ExpiresIn}'


class Resp:
    def __init__(s, code, o): s.status_code, s.body = code, json.dumps(o).encode()


class Req:
    def __init__(s, body=b'', query=None, headers=None): s._b, s.query_params, s.headers = body, query or {}, headers or {}
    async def stream(s): yield s._b


async def main():
    # r2.json: no file, disabled, incomplete or broken -> the local disk
    cfg = Path(os.environ['PV_R2_CONFIG'])
    assert BS.STORE is None and BS.load_r2(cfg) is None
    cfg.write_text('{"disabled": true}'); assert BS.load_r2(cfg) is None
    cfg.write_text('{"bucket": "pv", "access_key_id": "k"}'); assert BS.load_r2(cfg) is None
    cfg.write_text('not json'); assert BS.load_r2(cfg) is None

    old = await BS.put('vm_images', 'vi_0ld0000000000000', b'OLD', 'jpg')  # written before R2 was switched on
    assert BS.local(old)

    s3 = FakeS3(); BS.STORE = BS.R2(s3, 'pv')
    new = await BS.put('vm_images', 'vi_ne00000000000000', b'NEWER', 'jpg')
    assert new in s3.o and BS.local(new) is None  # R2 only
    assert await BS.get(new) == b'NEWER' and await BS.get(old) == b'OLD'  # local fallback
    assert await BS.size(new) == 5 and await BS.size(old) == 3 and await BS.size('vm_images/zz/vi_zz00000000.jpg') is None
    assert await BS.get('../etc/passwd') is None and await BS.size('../x.jpg') is None
    s3.deny = True  # a real R2 error is not "file missing"
    try: await BS.get(new); raise AssertionError('AccessDenied must raise')
    except ClientError: pass
    s3.deny = False

    # signed links: only for objects in R2, with the content type and disposition asked for
    url = await BS.signed_url(new, 'image/jpeg', 'inline', ttl=600)
    assert url.startswith('https://acc.r2.cloudflarestorage.com/pv/vm_images/ne/') and 'ct=image/jpeg' in url and 'ttl=600' in url
    assert await BS.signed_url(old, 'image/jpeg', 'inline') is None and await BS.signed_url('bad', 'x', 'y') is None

    await BS.remove(new); await BS.remove(old)
    assert new not in s3.o and not BS.local(old)

    # sweep: old objects of that kind only, across list pages
    keys = [await BS.put('vm_audio', f'va_{c}000000000000000', b'a', 'mp3') for c in 'abc']
    keep = await BS.put('vm_images', 'vi_0000000000000000', b'i', 'jpg')
    for k in keys[:2] + [keep]: s3.o[k] = (s3.o[k][0], datetime.now(timezone.utc) - timedelta(days=9))
    assert await BS.sweep('vm_audio', 8 * 86400) == 2 and set(s3.o) == {keys[2], keep}

    # FileBucket rows keep 'path'; the bytes are in R2
    db = AsyncMongoMockClient()['t']
    bucket = BS.FileBucket(db, 'issue_images')
    fid = await bucket.upload_from_stream('f' * 32, b'WEBP', metadata={'tenant_id': 't1'}, ext='webp')
    row = await db['issue_images.files'].find_one({'_id': fid})
    assert row['path'] in s3.o and await (await bucket.open_download_stream(fid)).read() == b'WEBP'
    await bucket.delete(fid); assert row['path'] not in s3.o

    # public files: in R2 -> 302 to a signed link; unsafe types still download as attachments
    A = types.SimpleNamespace(db=db, BASE='https://palverse.io', ORIGINS=('https://palverse.io',), J=Resp)
    tok = {'tenant_id': 't1', 'staff': 'max', 'chat': {'by': 'Ada', 'role': 'owner'}}
    up = lambda name, data: PF.agent_api(A, Req(data, {'name': name}), '/files', 'POST', tok)
    f = json.loads((await up('clip.mp4', b'\x00\x00\x00 ftypmp4')).body)['file']
    r = await PF.serve(A, Req(), f['url'][len('https://palverse.io'):], 'GET')
    loc = r.headers['location']
    assert r.status_code == 302 and 'ct=video/mp4' in loc and 'cd=inline' in loc and r.headers['cache-control'] == 'no-store'
    assert (await PF.coll(A).find_one({'id': f['id']}))['downloads'] == 1
    h = json.loads((await up('page.html', b'<script>alert(1)</script>')).body)['file']
    loc = (await PF.serve(A, Req(), h['url'][len('https://palverse.io'):], 'GET')).headers['location']
    assert 'ct=application/octet-stream' in loc and 'cd=attachment' in loc
    await PF.agent_api(A, Req(), f'/files/{f["id"]}', 'DELETE', tok)
    assert (await PF.serve(A, Req(), f['url'][len('https://palverse.io'):], 'GET')).status_code == 404

    # disk usage: a row's 'size' when it has one, else the file's size
    rel = await BS.put('vm_images', 'vi_51ze000000000000', b'x' * 7, 'jpg')
    await db.vm_images.insert_many([{'tenant_id': 't1', 'id': 'a', 'file': 'vm_images/zz/vi_nowhere0000.jpg', 'size': 100},
                                    {'tenant_id': 't1', 'id': 'b', 'file': rel}, {'tenant_id': 't2', 'id': 'c', 'file': rel, 'size': 5}])
    assert await RL._stat_sum(A, db.vm_images, 't1') == 107

    # mig_r2: dry run first, fill sizes, copy; local copies go only with --delete-local
    if mig_r2 is None: print('mig_r2 not here: migration checks skipped'); print('blobstore_r2_test ok'); return
    BS.STORE = None
    a = await BS.put('vm_audio', 'va_m1g0000000000000', b'voice', 'mp3'); b = await BS.put('agent_files', 'pf_m1g0000000000000', b'pdf!', 'pdf')
    (BS.ROOT / 'vm_audio' / 'm1' / '.va_tmp.mp3.ab12.tmp').write_bytes(b'partial')  # not a blobstore file: never copied
    s3m = FakeS3(); BS.STORE = BS.R2(s3m, 'pv')
    sdb = mongomock.MongoClient()['palverse']
    sdb.vm_audio.insert_one({'tenant_id': 't1', 'id': 'va_m1g0000000000000', 'file': a})
    mig_r2.main([], db=sdb)
    assert not s3m.o and 'size' not in sdb.vm_audio.find_one()  # dry run changes nothing
    try: mig_r2.main(['--delete-local'], db=sdb); raise AssertionError('--delete-local alone must refuse')
    except SystemExit: pass
    mig_r2.main(['--apply'], db=sdb)
    assert set(s3m.o) == {a, b} and sdb.vm_audio.find_one()['size'] == 5 and BS.local(a) and BS.local(b)
    mig_r2.main(['--apply', '--delete-local'], db=sdb)
    assert not BS.local(a) and not BS.local(b) and await BS.get(a) == b'voice'
    BS.STORE = None
    try: mig_r2.main(['--apply'], db=sdb); raise AssertionError('no R2 must refuse')
    except SystemExit: pass
    print('blobstore_r2_test ok')


asyncio.run(main())
