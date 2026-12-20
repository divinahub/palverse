"""Parity test: run against two base URLs (old Node, new Python). Secrets read from /secrets (never printed).
usage: python parity.py http://palverse-web http://palverse-web-py"""
import json, sys, threading, time, urllib.request, urllib.error, http.client, random
from urllib.parse import urlparse
PW = open('/secrets/password.txt').read().strip(); TOK = open('/secrets/ingest-token.txt').read().strip()
def req(base, method, path, body=None, h=None):
    u = urlparse(base); c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20)
    hh = dict(h or {}); b = None
    if body is not None: b = body if isinstance(body, (bytes, str)) else json.dumps(body); hh.setdefault('content-type', 'application/json')
    c.request(method, path, body=b, headers=hh); r = c.getresponse(); d = r.read(); c.close()
    return r.status, {k.lower(): v for k, v in r.getheaders()}, d
def shape(o):
    if isinstance(o, dict): return {k: shape(v) for k, v in o.items()}
    if isinstance(o, list): return [shape(o[0])] if o else []
    return type(o).__name__.replace('float', 'num').replace('int', 'num')
def run(base, tag):
    R = {}; ip = f'10.250.{random.randint(1,250)}.{random.randint(1,250)}'
    s, h, d = req(base, 'POST', '/api/login', {'password': 'nope'}, {'x-forwarded-for': ip}); R['wrong_pw'] = (s, d.decode())
    for _ in range(9): req(base, 'POST', '/api/login', {'password': 'nope'}, {'x-forwarded-for': ip})
    s, h, d = req(base, 'POST', '/api/login', {'password': PW}, {'x-forwarded-for': ip}); R['rate_limit'] = (s, d.decode())
    s, h, d = req(base, 'POST', '/api/login', {'password': PW}, {'x-forwarded-for': ip + '1'}); ck = h.get('set-cookie', '').split(';')[0]
    R['login'] = (s, d.decode(), h.get('set-cookie', '').split(';', 1)[1].strip() if ck else None)
    C = {'cookie': ck}
    R['noauth_api'] = req(base, 'GET', '/api/activity')[0:1] + (req(base, 'GET', '/api/activity')[2].decode(),)
    s, h, d = req(base, 'GET', '/'); R['noauth_page'] = (s, h.get('location'))
    R['login_page'] = (req(base, 'GET', '/login')[0], req(base, 'GET', '/login')[1].get('content-type'))
    for path in ['/', '/assets/office.js', '/assets/grok-logo.png', '/assets/models/people/wSuit.glb', '/README-bots.md', '/nope.js', '/..%2f..%2fetc/passwd']:
        s, h, d = req(base, 'GET', path, h=C); R['static ' + path] = (s, h.get('content-type'), h.get('cache-control'), h.get('x-content-type-options'), len(d))
    s, h, d = req(base, 'GET', '/api/models', h=C); m = json.loads(d); R['models'] = (s, sorted(x['id'] for x in m['models']), len(m['assign']), h.get('cache-control'))
    R['models_body'] = d
    s, h, d = req(base, 'GET', '/api/activity', h=C); a = json.loads(d); a2 = dict(a); a2.pop('served')
    R['activity_shape'] = shape(a); R['activity_ids'] = [b['id'] for b in a['bots']]; R['activity_status'] = s
    R['bad_token'] = req(base, 'POST', '/api/events', {'bot': 'quality', 'type': 'message'}, {'authorization': 'Bearer x'})[0]
    R['bad_bot'] = req(base, 'POST', '/api/events', {'bot': 'grok', 'type': 'message'}, {'authorization': 'Bearer ' + TOK})[2].decode()
    # SSE
    got = {}; ev = threading.Event()
    def sse():
        u = urlparse(base); c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20); c.request('GET', '/api/stream', headers=C); r = c.getresponse()
        got['h'] = (r.status, r.getheader('content-type')); buf = ''
        while 'parity-' + tag not in buf and len(buf) < 2_000_000:
            ch = r.read1(65536).decode('utf-8', 'replace')
            if not ch: break
            buf += ch; ev.set() if 'event: activity' in buf else None
        got['first'] = buf.split('\n', 1)[0]; got['seen'] = 'parity-' + tag in buf and 'event: event' in buf
    t = threading.Thread(target=sse, daemon=True); t.start(); ev.wait(10); time.sleep(.5)
    s, h, d = req(base, 'POST', '/api/events', {'bot': 'quality', 'type': 'message', 'text': 'parity-' + tag, 'staff': 'Ella · QA'}, {'authorization': 'Bearer ' + TOK})
    eid = json.loads(d).get('id'); R['post'] = (s, sorted(json.loads(d)))
    t.join(10); R['sse'] = (got.get('h'), got.get('first'), got.get('seen'))
    a = json.loads(req(base, 'GET', '/api/activity', h=C)[2]); R['in_feed'] = any(f['id'] == eid for f in a['feed'])
    R['delete'] = req(base, 'DELETE', f'/api/events/{eid}', h={'authorization': 'Bearer ' + TOK})[0::2]
    R['delete_again'] = req(base, 'DELETE', f'/api/events/{eid}', h={'authorization': 'Bearer ' + TOK})[0::2]
    R['delete_noauth'] = req(base, 'DELETE', '/api/events/1')[0]
    s, h, d = req(base, 'GET', '/api/logout'); R['logout'] = (s, h.get('location'), h.get('set-cookie'))
    R['forged_cookie'] = req(base, 'GET', '/api/activity', h={'cookie': 'pv_s=99999999999999.abc'})[0]
    return R, ck
A, ckA = run(sys.argv[1], 'node'); B, ckB = run(sys.argv[2], 'py')
# cross-cookie: cookie signed by one works on the other
A['cross_cookie'] = req(sys.argv[2], 'GET', '/api/activity', h={'cookie': ckA})[0]; B['cross_cookie'] = req(sys.argv[1], 'GET', '/api/activity', h={'cookie': ckB})[0]
ok = True
for k in A:
    va, vb = A[k], B[k]
    if k in ('login',): va, vb = (va[0], va[1], va[2] and va[2].split(';', 1)[1]), (vb[0], vb[1], vb[2] and vb[2].split(';', 1)[1])
    same = va == vb; ok &= same
    show = '(bytes)' if k == 'models_body' else ('' if same else f' node={va!r}\n      py  ={vb!r}')
    print(('PASS ' if same else 'DIFF ') + k + ('' if same or k == 'models_body' else '\n     ' + show) if not same else 'PASS ' + k)
print('ALL_PASS' if ok else 'SOME_DIFF')
