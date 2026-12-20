# Protocol test: per-bot tokens, scoping, revoke/rotate, rate limit. Reads tokens from files (never printed).
# Expects $PV_SECRETS_DIR/{ingest-token.txt,tokens/<bot>.txt}. Env: PV_BASE (https://palverse.io), PV_RESOLVE (optional curl --resolve host:443:ip).
import os
import json, subprocess, sys, time
D=os.environ.get('PV_SECRETS_DIR', 'secrets'); BASE=os.environ.get('PV_BASE', 'https://palverse.io').rstrip('/')
tok=lambda b: open(f'{D}/tokens/{b}.txt').read().strip()
M=open(f'{D}/ingest-token.txt').read().strip()
def call(method, path, t=None, body=None, cookie=None):
    a=['curl','-sS',*(['--resolve',os.environ['PV_RESOLVE']] if os.environ.get('PV_RESOLVE') else []),'-X',method,BASE+path,'-o','/tmp/.pb','-w','%{http_code} %{content_type}']
    if t is not None: a+=['-H','@-']
    if body is not None: a+=['-H','Content-Type: application/json','-d',json.dumps(body)]
    o=subprocess.run(a,input=(f'Authorization: Bearer {t}\n' if t is not None else ''),capture_output=True,text=True).stdout.split(' ',1)
    return int(o[0]), open('/tmp/.pb',errors='replace').read()
R=[]
def ok(name,cond,info=''): R.append(cond); print(('PASS ' if cond else 'FAIL ')+name+(' '+info if not cond else ''))
s,b=call('GET','/docs'); ok('/docs public 200 html', s==200 and 'Palverse bot protocol' in b, str(s))
s,b=call('GET','/api/protocol.json'); ok('/api/protocol.json public', s==200 and json.loads(b)['rate_limit'].startswith('60'), str(s))
ok('/api/activity still needs viewer login', call('GET','/api/activity')[0]==401)
ids=[]
for bot in ['brain','growth','product','quality','astro']:
    s,b=call('POST','/api/events',tok(bot),{'type':'message','text':'protocol test (ignore)'}); ok(f'{bot} token post (bot inferred) 201', s==201, f'{s} {b}')
    if s==201: ids.append((bot,json.loads(b)['id']))
s,b=call('POST','/api/events',tok('growth'),{'bot':'growth','type':'idle','text':'protocol test'}); ok('explicit own bot 201', s==201, str(s))
if s==201: ids.append(('growth',json.loads(b)['id']))
ok('cross-bot post 403', call('POST','/api/events',tok('growth'),{'bot':'quality','type':'message','text':'x'})[0]==403)
ok('cross-bot delete 403', call('DELETE',f'/api/events/{ids[0][1]}',tok('growth'))[0]==403)
ok('bot token on admin endpoint 403', call('POST','/api/tokens/growth',tok('growth'))[0]==403)
ok('bad type 400', call('POST','/api/events',tok('quality'),{'type':'nope'})[0]==400)
ok('no token 401', call('POST','/api/events',None,{'type':'message'})[0]==401)
ok('bogus token 401', call('POST','/api/events','pvb_bogus',{'type':'message'})[0]==401)
s,b=call('POST','/api/events',tok('quality'),{'type':'message','text':'L'*300}); i=json.loads(b)['id']; ids.append(('quality',i))
s2,b2=call('GET','/api/activity'); # needs cookie -> skip; check via own delete
for bot,i in ids: s,_=call('DELETE',f'/api/events/{i}',tok(bot)); ok(f'own delete {bot}#{i} 200', s==200, str(s))
# revoke + rotate astro
old=tok('astro'); s,b=call('DELETE','/api/tokens/astro',M); ok('admin revoke 200', s==200 and json.loads(b)['revoked']==1, b)
ok('revoked token 401', call('POST','/api/events',old,{'type':'message','text':'x'})[0]==401)
s,b=call('POST','/api/tokens/astro',M); t=json.loads(b).get('token','')
import os; fd=os.open(f'{D}/tokens/astro.txt',os.O_WRONLY|os.O_TRUNC|os.O_CREAT,0o600); os.write(fd,t.encode()); os.close(fd)
ok('admin rotate 201 + new token works', s==201 and t.startswith('pvb_'))
s,b=call('POST','/api/events',tok('astro'),{'type':'message','text':'protocol test (ignore)'}); ok('rotated astro token post 201', s==201)
if s==201: ok('cleanup rotated', call('DELETE',f"/api/events/{json.loads(b)['id']}",tok('astro'))[0]==200)
codes=[call('DELETE','/api/events/999999999',tok('quality'))[0] for _ in range(62)]
ok('rate limit 60/min -> 429', codes[:60].count(404)==60 and codes[60]==429, str(codes[58:]))
print('RESULT', sum(R),'/',len(R))
