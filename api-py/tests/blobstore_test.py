"""blobstore: pictures, voice clips, videos and issue files kept as files; MongoDB rows keep the path.
Run: PV_FILES_DIR=$(mktemp -d) python api-py/tests/blobstore_test.py   (needs motor/bson, as in the API image)"""
import asyncio, os, sys, tempfile, time
from pathlib import Path

os.environ.setdefault('PV_FILES_DIR', tempfile.mkdtemp(prefix='pv-files-test-'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blobstore as BS  # noqa: E402


class Cur:
    def __init__(s, d): s.d = d
    def __aiter__(s): s.i = iter(list(s.d)); return s
    async def __anext__(s):
        try: return next(s.i)
        except StopIteration: raise StopAsyncIteration


class Coll:
    def __init__(s): s.d = []
    def _m(s, x, q): return all(x.get(k) == v for k, v in q.items())
    async def insert_one(s, x): s.d.append(dict(x))
    async def find_one(s, q, proj=None): return next((dict(x) for x in s.d if s._m(x, q)), None)
    def find(s, q, proj=None): return Cur([dict(x) for x in s.d if s._m(x, q)])
    async def delete_one(s, q):
        hit = next((x for x in s.d if s._m(x, q)), None)
        if hit is not None: s.d.remove(hit)


class DB(dict):
    def __missing__(s, k): s[k] = Coll(); return s[k]


async def main():
    # paths are validated: no traversal, ids only
    for bad in ('../x.jpg', 'vm_images/ab/../../x.jpg', '/etc/passwd', 'vm_images/ab/x y.jpg'):
        try: BS.path(bad); raise AssertionError(bad)
        except ValueError: pass
    try: BS.rel_path('vm_images', '../../x', 'jpg'); raise AssertionError('id')
    except ValueError: pass
    assert BS.rel_path('vm_images', 'vi_3fa0', 'jpg') == 'vm_images/3f/vi_3fa0.jpg'

    # put/get, legacy rows, no temp files left, private permissions
    rel = await BS.put('vm_images', 'vi_0123456789abcdef', b'JPEG', 'jpg')
    assert await BS.get(rel) == b'JPEG' and await BS.blob({'file': rel}, 'jpg') == b'JPEG'
    assert await BS.blob({'jpg': b'OLD'}, 'jpg') == b'OLD' and await BS.blob(None, 'jpg') is None
    assert not [p for p in BS.path(rel).parent.iterdir() if p.name.endswith('.tmp')]
    assert BS.path(rel).stat().st_mode & 0o777 == 0o600

    # remove_rows deletes rows and their files, old rows without a file too
    coll = Coll(); coll.d = [{'_id': 1, 'tenant_id': 't', 'id': 'vi_0123456789abcdef', 'file': rel}, {'_id': 2, 'tenant_id': 't', 'id': 'vi_old', 'jpg': b'x'}]
    await BS.remove_rows(coll, {'tenant_id': 't', 'id': 'vi_0123456789abcdef'})
    assert not BS.path(rel).exists() and [x['_id'] for x in coll.d] == [2]
    await BS.remove_rows(coll, {'tenant_id': 't', 'id': 'vi_old'}); assert coll.d == []

    # sweep removes only old files of that kind
    old = await BS.put('vm_audio', 'va_aaaaaaaaaaaaaaaa', b'old', 'mp3'); new = await BS.put('vm_audio', 'va_bbbbbbbbbbbbbbbb', b'new', 'mp3')
    os.utime(BS.path(old), (time.time() - 9 * 86400,) * 2)
    assert await BS.sweep('vm_audio', 8 * 86400) == 1 and not BS.path(old).exists() and BS.path(new).exists()

    # FileBucket: GridFS-shaped rows, bytes on disk; uploads from before the move still go through GridFS
    db = DB(); bucket = BS.FileBucket(db, 'issue_images')
    calls = []
    class Legacy:
        async def open_download_stream(s, fid): calls.append(('read', fid)); return BS._Stream(b'from-gridfs')
        async def delete(s, fid): calls.append(('delete', fid))
    bucket.legacy = Legacy()
    fid = await bucket.upload_from_stream('f' * 32, b'WEBP', metadata={'tenant_id': 't'}, ext='webp')
    row = db['issue_images.files'].d[0]
    assert row['filename'] == 'f' * 32 and row['length'] == 4 and row['metadata']['tenant_id'] == 't' and row['path'].endswith('.webp')
    assert await (await bucket.open_download_stream(fid)).read() == b'WEBP'
    await bucket.delete(fid); assert not db['issue_images.files'].d and not BS.path(row['path']).exists()
    assert await (await bucket.open_download_stream('old-id')).read() == b'from-gridfs'
    await bucket.delete('old-id'); assert calls == [('read', 'old-id'), ('delete', 'old-id')]
    print('blobstore_test ok')


asyncio.run(main())
