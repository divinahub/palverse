"""Binary data (pictures, voice clips, videos, issue attachments, agent public files) kept as files instead of inside MongoDB.

Where the bytes live (docs/storage-migration.md):
  - Cloudflare R2 when <secrets>/r2.json is set: new files go to the bucket, object key = the relative path below.
    Reads, deletes and sizes fall back to the local folder, so files not copied yet (deploy/migrations/mig_r2.py) keep working.
  - otherwise PV_FILES_DIR (production: host /root/palverse-data/files mounted at /data/files; private,
    never the public /media folder).
A MongoDB row keeps only the relative path in 'file' (and its 'size'):
  vm_images / fp_images   {'file': 'vm_images/3f/vi_3f...jpg'}   (was 'jpg' bytes)
  vm_audio                {'file': 'vm_audio/9a/va_9a...mp3'}    (was 'mp3' bytes)
  GridFS buckets          FileBucket keeps <bucket>.files rows ({filename, length, metadata, path}) and no chunks.
Rows written before the move still hold their bytes (or real GridFS chunks) and keep working: blob() and
FileBucket fall back to them. deploy/migrations/mig_files.py moves the old rows.
"""
import asyncio, json, os, re, secrets, time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get('PV_FILES_DIR', '/data/files'))
R2_CONFIG = Path(os.environ.get('PV_R2_CONFIG') or os.path.join(os.environ.get('PV_SECRETS', '/secrets'), 'r2.json'))
_REL = re.compile(r'[a-z_]+/[0-9a-z]{2}/[A-Za-z0-9_]{6,64}\.[a-z0-9]{2,5}')
_ID = re.compile(r'[A-Za-z0-9_]{6,64}')
_MISSING = {'NoSuchKey', 'NotFound', '404'}


def _missing(e): return str(((getattr(e, 'response', None) or {}).get('Error') or {}).get('Code')) in _MISSING


class R2:
    """The bucket: a boto3 S3 client pointed at R2 (tests pass a fake with the same methods). Calls block: run them in a thread."""
    def __init__(self, client, bucket): self.client, self.bucket = client, bucket

    def put(self, key, data): self.client.put_object(Bucket=self.bucket, Key=key, Body=data)

    def get(self, key):
        try: return self.client.get_object(Bucket=self.bucket, Key=key)['Body'].read()
        except Exception as e:
            if _missing(e): return None
            raise

    def size(self, key):
        try: return int(self.client.head_object(Bucket=self.bucket, Key=key)['ContentLength'])
        except Exception as e:
            if _missing(e): return None
            raise

    def delete(self, key): self.client.delete_object(Bucket=self.bucket, Key=key)

    def listing(self, prefix):
        token = None
        while True:
            page = self.client.list_objects_v2(Bucket=self.bucket, Prefix=prefix, **({'ContinuationToken': token} if token else {}))
            yield from page.get('Contents') or []
            if not page.get('IsTruncated'): return
            token = page.get('NextContinuationToken')

    def url(self, key, ttl, mime, disposition):
        return self.client.generate_presigned_url('get_object', ExpiresIn=ttl, Params={
            'Bucket': self.bucket, 'Key': key, 'ResponseContentType': mime, 'ResponseContentDisposition': disposition})


def load_r2(config=R2_CONFIG):
    """The bucket from r2.json {account_id, access_key_id, secret_access_key, bucket[, endpoint]}; None = the local folder.
    {"disabled": true} or no file keeps files on the local disk."""
    try: cfg = json.loads(Path(config).read_text())
    except (OSError, ValueError): return None
    if not isinstance(cfg, dict) or cfg.get('disabled'): return None
    if not all(cfg.get(k) for k in ('access_key_id', 'secret_access_key', 'bucket')) or not (cfg.get('account_id') or cfg.get('endpoint')):
        print(f'blobstore: {config} is incomplete; files stay on the local disk', flush=True); return None
    import boto3
    from botocore.config import Config
    client = boto3.client(
        's3', endpoint_url=cfg.get('endpoint') or f'https://{cfg["account_id"]}.r2.cloudflarestorage.com', region_name='auto',
        aws_access_key_id=cfg['access_key_id'], aws_secret_access_key=cfg['secret_access_key'],
        config=Config(signature_version='s3v4', connect_timeout=10, read_timeout=120, retries={'max_attempts': 4, 'mode': 'standard'},
                      request_checksum_calculation='when_required', response_checksum_validation='when_required'))
    print(f'blobstore: files in R2 bucket {cfg["bucket"]}', flush=True)
    return R2(client, cfg['bucket'])


STORE = load_r2()  # None: the local folder only


def rel_path(kind, ident, ext):
    ident = str(ident)
    if not re.fullmatch(r'[a-z_]+', kind) or not _ID.fullmatch(ident) or not re.fullmatch(r'[a-z0-9]{2,5}', ext):
        raise ValueError('invalid file id')
    shard = ident.split('_', 1)[-1][:2].lower()
    return f'{kind}/{shard if re.fullmatch(r"[0-9a-z]{2}", shard) else "00"}/{ident}.{ext}'


def path(rel):
    if not isinstance(rel, str) or not _REL.fullmatch(rel):
        raise ValueError('invalid file path')
    return ROOT / rel


def _check(rel):
    path(rel)  # raises ValueError for anything but '<kind>/<2>/<id>.<ext>'
    return rel


def _write(rel, data):
    if STORE:
        STORE.put(_check(rel), data); return rel
    return _write_local(rel, data)


def _write_local(rel, data):
    target = path(rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f'.{target.name}.{secrets.token_hex(4)}.tmp')
    try:
        with open(tmp, 'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    finally:
        if tmp.exists(): tmp.unlink()
    return rel


def _read(rel):
    try: _check(rel)
    except ValueError: return None
    if STORE and (data := STORE.get(rel)) is not None: return data
    try: return path(rel).read_bytes()
    except OSError: return None


def _remove(rel):
    try: _check(rel)
    except ValueError: return
    if STORE: STORE.delete(rel)
    try: path(rel).unlink()
    except OSError: pass


def _size(rel):
    """Bytes of a file; None when it is nowhere."""
    try: _check(rel)
    except ValueError: return None
    if STORE and (n := STORE.size(rel)) is not None: return n
    try: return path(rel).stat().st_size
    except OSError: return None


async def size(rel): return await asyncio.to_thread(_size, rel)


def local(rel):
    """The file on this server's disk, None when it is not there (R2 only, or never existed)."""
    try: p = path(rel)
    except ValueError: return None
    return p if p.is_file() else None


def _signed_url(rel, mime, disposition, ttl):
    if not STORE or STORE.size(_check(rel)) is None: return None
    return STORE.url(rel, ttl, mime, disposition)


async def signed_url(rel, mime, disposition, ttl=3600):
    """A short-lived link to the R2 object, answered with this content type and disposition; None when it is not in R2."""
    try: return await asyncio.to_thread(_signed_url, rel, mime, disposition, ttl)
    except ValueError: return None


async def put(kind, ident, data, ext):
    """Save bytes -> relative path to store in the row's 'file'."""
    return await asyncio.to_thread(_write, rel_path(kind, ident, ext), bytes(data))


async def get(rel): return await asyncio.to_thread(_read, rel)


async def remove(rel):
    if rel: await asyncio.to_thread(_remove, rel)


async def blob(doc, field):
    """The bytes of a row: its file, else (rows from before the move) the bytes kept in the row."""
    if not doc: return None
    if doc.get('file'): return await get(doc['file'])
    return bytes(doc[field]) if doc.get(field) is not None else None


async def remove_rows(coll, query):
    """Delete the rows matching query and their files."""
    async for r in coll.find(query, {'file': 1}):
        await remove(r.get('file'))
        await coll.delete_one({'_id': r['_id']})


def _sweep(kind, max_age_s):
    if not re.fullmatch(r'[a-z_]+', kind): raise ValueError('invalid kind')
    folder, cut, n = ROOT / kind, time.time() - max_age_s, 0
    if folder.is_dir():
        for f in folder.glob('*/*'):
            try:
                if f.is_file() and f.stat().st_mtime < cut: f.unlink(); n += 1
            except OSError: pass
    if STORE:
        for o in list(STORE.listing(kind + '/')):
            lm = o.get('LastModified')
            if lm and lm.timestamp() < cut: STORE.delete(o['Key']); n += 1
    return n


async def sweep(kind, max_age_s):
    """Delete a kind's files older than max_age_s (their rows expire by a TTL index, so nothing points to them)."""
    return await asyncio.to_thread(_sweep, kind, max_age_s)


class _Stream:
    def __init__(self, data): self._data = data
    async def read(self): return self._data


class FileBucket:
    """The part of AsyncIOMotorGridFSBucket the app uses, storing the bytes as files.

    Rows stay in <bucket>.files (same queries as GridFS: filename, metadata.*) with 'path' added; files
    uploaded to real GridFS before the move are still read and deleted through GridFS."""
    def __init__(self, db, bucket_name, kind=None):
        self.db, self.bucket_name = db, bucket_name
        self.files, self.kind = db[bucket_name + '.files'], kind or bucket_name
        self._legacy = None

    @property
    def legacy(self):  # real GridFS, only for files uploaded before the move
        if self._legacy is None:
            from motor.motor_asyncio import AsyncIOMotorGridFSBucket
            self._legacy = AsyncIOMotorGridFSBucket(self.db, bucket_name=self.bucket_name)
        return self._legacy

    @legacy.setter
    def legacy(self, bucket): self._legacy = bucket

    async def upload_from_stream(self, filename, data, metadata=None, ext='bin'):
        from bson import ObjectId
        fid = ObjectId(); data = bytes(data)
        rel = await put(self.kind, str(fid), data, ext)
        await self.files.insert_one({'_id': fid, 'filename': filename, 'length': len(data), 'chunkSize': 0,
                                     'uploadDate': datetime.now(timezone.utc), 'metadata': metadata or {}, 'path': rel})
        return fid

    async def open_download_stream(self, fid):
        row = await self.files.find_one({'_id': fid}, {'path': 1})
        if row and row.get('path'):
            data = await get(row['path'])
            if data is None: raise FileNotFoundError(row['path'])
            return _Stream(data)
        return await self.legacy.open_download_stream(fid)

    async def delete(self, fid):
        row = await self.files.find_one({'_id': fid}, {'path': 1})
        if row and row.get('path'):
            await remove(row['path']); await self.files.delete_one({'_id': fid})
        else:
            await self.legacy.delete(fid)
