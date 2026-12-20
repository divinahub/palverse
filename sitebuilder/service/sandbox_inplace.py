"""One sandboxed agent turn inside this container (RA_SANDBOX_MODE=inplace, remote_agents.sandbox_cmd), in place of a gVisor container:
    python3 -I sandbox_inplace.py <env-file> <workdir> <program> [args...]
The program gets only the turn's variables from the env file (read, then deleted), this container's PATH and its image settings, and a
fresh HOME that is removed afterwards (for a workspace with skill packs: its kept ~/.cache linked in, and TMPDIR on disk). It runs in the
agent's folder. remote_agents stops a turn by killing this process group."""
import os, shutil, subprocess, sys, tempfile

KEEP = ('PATH', 'LANG', 'LC_ALL', 'TZ', 'SSL_CERT_FILE', 'SSL_CERT_DIR', 'DISABLE_AUTOUPDATER', 'DISABLE_TELEMETRY', 'DISABLE_ERROR_REPORTING',
        'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC', 'PIP_USER', 'PIP_BREAK_SYSTEM_PACKAGES')


def main(argv):
    if len(argv) < 4: print('usage: sandbox_inplace.py <env-file> <workdir> <program> [args...]', file=sys.stderr); return 2
    env_file, work, args = argv[1], argv[2], argv[3:]
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    with open(env_file, encoding='utf-8') as f:
        for line in f:
            key, sep, value = line.rstrip('\n').partition('=')
            if sep and key: env[key] = value
    os.unlink(env_file)  # the secrets leave the disk before the agent starts
    cache, tmp = env.pop('RA_INPLACE_CACHE', ''), env.pop('RA_INPLACE_TMP', '')  # a skill-pack workspace's folders (remote_agents.inplace_dirs)
    home = tempfile.mkdtemp(prefix='agent-home-')
    env['HOME'] = home; env.setdefault('LANG', 'C.UTF-8')
    if cache and os.path.isdir(cache): os.symlink(cache, os.path.join(home, '.cache'))  # kept between turns: what tools download once
    if tmp and os.path.isdir(tmp): env['TMPDIR'] = tmp  # on disk, removed after the turn
    try: return subprocess.call(args, cwd=work, env=env, stdin=subprocess.DEVNULL)
    finally: shutil.rmtree(home, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
