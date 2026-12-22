"""Run only disposable workers, never signal a real service or use a saved pairing."""
import os, subprocess, sys, tempfile, uuid
from pathlib import Path
import palverse_agent as agent

assert agent.server_key({'server': 'HTTPS://PALVERSE.IO:443/'}) == 'https://palverse.io'
assert agent.server_key({'server': 'http://Test:80/'}) == 'http://test'
assert agent.server_key({'server': 'https://Test:8443/sub/'}) == 'https://test:8443/sub'

child = """
import sys, time
from pathlib import Path
import palverse_agent as p
p.CONF = Path(sys.argv[1]) / 'first' / 'config.json'
p.instance_dir = lambda: Path(sys.argv[1]) / 'private'
p.save({'server': sys.argv[2]})
assert p.claim_worker()
print('ready', flush=True)
time.sleep(20)
"""
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    server = 'https://' + uuid.uuid4().hex + '.invalid'
    agent.CONF = base / 'second' / 'config.json'
    agent.instance_dir = lambda: base / 'private'
    agent.save({'server': server.upper() + ':443/'})
    proc = subprocess.Popen([sys.executable, '-B', '-c', child, tmp, server],
                            cwd=Path(__file__).parent, stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == 'ready'
        assert not agent.claim_worker()
        other = agent.acquire_server(server + ':8443')
        assert other is not None
        agent.release_server(other)
        info = agent.duplicate_info()
        assert info['duplicate'] == server and info['target']
        for stale in [(server, '0' * 32), (server + ':8443', info['target'])]:
            try: agent.request_takeover(*stale)
            except RuntimeError: pass
            else: raise AssertionError('stale takeover accepted')
        assert proc.poll() is None
        agent.request_takeover(server, info['target'])
        assert proc.wait(timeout=3) == 0
        assert agent.acquire_server(server) is None
        assert agent.read_owner(server) != info['target']
    finally:
        if proc.poll() is None: proc.terminate()
        proc.wait()
        if agent._LOCK: agent._LOCK.close()
        if agent._SERVER_LOCK is not None: agent.release_server(agent._SERVER_LOCK)
print('Duplicate detection, independent servers, stale confirmation and takeover passed')
