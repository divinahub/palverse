"""netsafe: outgoing requests to workspace-given URLs never reach private or local networks. Fake DNS, no network.
Run: PV_SRV=api-py python api-py/tests/netsafe_test.py"""
import os, socket, sys, urllib.request
sys.path.insert(0, os.environ.get('PV_SRV', '/srv'))
import netsafe as NS

DNS = {'mcp.example.com': ['93.184.215.14'], 'evil.example.com': ['10.0.0.5'], 'meta.example.com': ['169.254.169.254'],
       'loop.example.com': ['127.0.0.1'], 'v6loop.example.com': ['::1'], 'mapped.example.com': ['::ffff:127.0.0.1'],
       'mixed.example.com': ['93.184.215.14', '192.168.1.9'], 'cgnat.example.com': ['100.64.0.1']}
def fake_getaddrinfo(host, port, *a, **k):
    if host not in DNS: raise socket.gaierror('not found')
    return [(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, port)) for ip in DNS[host]]
NS.socket.getaddrinfo = fake_getaddrinfo

def refused(url, why):
    try: NS.check(url)
    except NS.UnsafeURL as e: assert why in str(e), (url, str(e)); return
    raise AssertionError(f'{url} was allowed')

assert NS.check('https://mcp.example.com/mcp') == 'https://mcp.example.com/mcp'
refused('http://mcp.example.com/mcp', 'only https')
refused('ftp://mcp.example.com/', 'only https')
refused('https://user:pw@mcp.example.com/', 'user name')
refused('https://nowhere.example.com/', 'could not be found')
for host in ('evil', 'meta', 'loop', 'v6loop', 'mapped', 'mixed', 'cgnat'):  # private, metadata, loopback, v4-mapped, any bad address, CGNAT
    refused(f'https://{host}.example.com/mcp', 'private or local')

# a redirect into the private network is refused (and https -> http is never followed)
h = NS._Redirects(); rq = urllib.request.Request('https://mcp.example.com/mcp')
for target in ('https://meta.example.com/latest/meta-data', 'http://mcp.example.com/x'):
    try: h.redirect_request(rq, None, 302, 'Found', {}, target); raise AssertionError(target)
    except NS.UnsafeURL: pass
assert h.redirect_request(rq, None, 302, 'Found', {}, 'https://mcp.example.com/v2') is not None

# a self-hosted copy may allow its own private network
NS.ALLOW_PRIVATE = True
assert NS.check('https://evil.example.com/mcp')
refused('http://evil.example.com/mcp', 'only https')  # still https only
NS.ALLOW_PRIVATE = False
print('netsafe_test ok')
