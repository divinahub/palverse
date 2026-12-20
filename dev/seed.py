"""Demo data for a local copy (docker compose runs it after the API is up; safe to run again).

Makes the default workspace ("palverse", the agents in api/bots.json) owned by PV_OWNER_EMAIL, then posts a little office activity
through the public bot API (/api/events) with the local ingest token, the same way a real bot would.
Env: MONGO_URL, PV_OWNER_EMAIL, PV_SECRETS (ingest-token.txt), PV_API (default http://api)."""
import json, os, sys, time, urllib.request
from pymongo import MongoClient

T = 'palverse'  # the default workspace (app.py DEF_T): its agents come from api/bots.json
owner = os.environ.get('PV_OWNER_EMAIL', '').strip().lower()
if '@' not in owner: sys.exit('Set PV_OWNER_EMAIL (see .env.example).')
api = os.environ.get('PV_API', 'http://api').rstrip('/')
db = MongoClient(os.environ['MONGO_URL'], serverSelectionTimeoutMS=10000).get_default_database()
now = int(time.time() * 1000)

db.tenants.update_one({'id': T}, {'$setOnInsert': {'id': T, 'name': 'Demo Office', 'owner_email': owner, 'created': now,
                                                   'settings': {'theme': 'zen', 'ws': 'room', 'style': 'realistic'}}}, upsert=True)
db.memberships.update_one({'tenant_id': T, 'email': owner}, {'$setOnInsert': {'tenant_id': T, 'email': owner, 'role': 'owner', 'status': 'active',
                                                                              'invited_by': 'seed', 'name': 'Demo Owner', 'created': now}}, upsert=True)
if not db.versions.count_documents({'tenant_id': T}):
    db.versions.insert_many([{'tenant_id': T, 'name': '1.0.0', 'status': 'current', 'notes': '', 'order': 1, 'created': now},
                             {'tenant_id': T, 'name': '1.1.0', 'status': 'upcoming', 'notes': '', 'order': 2, 'created': now}])

token = open(os.path.join(os.environ.get('PV_SECRETS', '/secrets'), 'ingest-token.txt'), encoding='utf-8').read().strip()
EVENTS = [('brain', 'task_started', 'Planning the Q1 roadmap'), ('brain', 'message', 'Drafted three launch posts'),
          ('brain', 'task_done', 'Roadmap shared with the team')]  # the one demo agent, Alex (api/bots.json), as in a fresh install
if not db.events.count_documents({'text': EVENTS[0][2]}):  # once: a second run does not repeat the activity
    for bot, typ, text in EVENTS:
        rq = urllib.request.Request(f'{api}/api/events', data=json.dumps({'bot': bot, 'type': typ, 'text': text}).encode(),
                                    headers={'content-type': 'application/json', 'authorization': f'Bearer {token}'})
        try: urllib.request.urlopen(rq, timeout=10).read()
        except Exception as e: print(f'event for {bot} not posted: {e}', flush=True)

print(f'\nReady. Open {os.environ.get("PV_ORIGINS", "http://localhost:8080").split(",")[0]} → Dev sign-in → {owner}\n', flush=True)
