"""The builder's state lives in Palverse's MongoDB (no local database files), in builder_* collections:
builder_crawls, builder_jobs (service), builder_transcripts, builder_ra_chrome, builder_ra_claude, builder_ra_claude_usage
(remote agents). The gateway keeps its own builder_gw_* collections (gateway/app.py, own container).

SB_MONGO_URL: mongodb://palverse_builder:<pass>@api-server:27018/palverse?authSource=palverse
(from secrets/mongo.env via the systemd EnvironmentFile). Tests use mongomock:// (one in-memory server per process).
"""
import os

_MOCK = None


def connect(url=None):
    """-> the default database of url (SB_MONGO_URL)."""
    global _MOCK
    url = url or os.environ.get('SB_MONGO_URL') or ''
    if url.startswith('mongomock://'):
        import mongomock
        _MOCK = _MOCK or mongomock.MongoClient()
        return _MOCK[url.removeprefix('mongomock://').strip('/') or 'palverse']
    if not url: raise SystemExit('SB_MONGO_URL is not set (secrets/mongo.env)')
    from pymongo import MongoClient
    return MongoClient(url, serverSelectionTimeoutMS=10000, appname='palverse-builder').get_default_database()


def row(doc):
    """A MongoDB document as the dict the old SQLite rows gave (no _id)."""
    if not doc: return None
    doc = dict(doc); doc.pop('_id', None)
    return doc
