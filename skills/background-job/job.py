"""Background jobs: run a long command (a video render, a big build or export) after this turn, in its own sandbox, instead of
inside the turn (a turn is stopped after 15 minutes). Palverse starts the next turn in this chat when the job ends.

    python3 job.py start [--label TEXT] [--max-minutes N] [--cwd FOLDER] -- COMMAND [ARGS...]
    python3 job.py status [JOB_ID]
    python3 job.py cancel JOB_ID
    python3 job.py ask --prompt TEXT [--secret] [--wait-minutes N]    (inside a job only: prints the person's answer)

It only writes a request in the workspace (palverse-jobs/requests/); the agent host checks it and runs it when the turn ends
(sitebuilder/service/remote_agents.py: pickup_jobs, run_job), and writes palverse-jobs/<id>/status.json and log.txt.
`ask` runs inside the job: it writes the question in the job's private folder ($PALVERSE_JOB_DIR, never the workspace), Palverse
asks the chat, and the answer comes back there (answer.json), never through the agent. Exit 0: the answer on stdout; 2: nobody
answered in time; 3: the person skipped it (/cancel)."""
import argparse, json, os, secrets, sys, time
from pathlib import Path

DIR = 'palverse-jobs'


def workspace():
    """The agent's workspace: <agents>/<workspace>/<agent>/work (beside its history/), even when the shell is in a subfolder."""
    here = Path.cwd().resolve()
    for p in (here, *here.parents):
        if p.name == 'work' and (p.parent / 'history').is_dir(): return p
    return here


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.part')
    tmp.write_text(text, encoding='utf-8'); os.replace(tmp, path)


def start(a, ws):
    argv = a.command[1:] if a.command[:1] == ['--'] else a.command
    if not argv: sys.exit('Give the command after --, e.g.: job.py start --label "Render" -- python3 render.py --fps 24')
    cwd = Path(a.cwd).resolve() if a.cwd else Path.cwd().resolve()
    try: rel = cwd.relative_to(ws).as_posix()
    except ValueError: sys.exit('--cwd must be a folder in your workspace.')
    if not cwd.is_dir(): sys.exit(f'{a.cwd} is not a folder.')
    jid = 'j_' + secrets.token_hex(6)
    write(ws / DIR / 'requests' / f'{jid}.json', json.dumps({'id': jid, 'label': a.label or ' '.join(argv)[:80], 'argv': argv,
                                                             'cwd': rel, 'max_minutes': a.max_minutes, 'asked': time.time()}))
    print(f'{jid} queued: "{a.label or argv[0]}" (stopped after {a.max_minutes:g} minutes at most).\n'
          'It starts when this turn ends, in its own sandbox with your workspace; its output goes to '
          f'{DIR}/{jid}/log.txt. Palverse sends you a message in this chat when it ends.\n'
          'Now tell the person what is running and about how long it takes, then end your reply. Do not wait for it.')


def show(d):
    try: s = json.loads((d / 'status.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return None
    t0, t1 = s.get('started'), s.get('ended') or time.time()
    took = f', {(t1 - t0) / 60:.0f} min' if t0 else ''
    return f"{s.get('id')}  {s.get('status')}{took}  {s.get('label') or ''}" + (f"\n    {s['error']}" if s.get('error') else '')


def status(a, ws):
    base = ws / DIR
    if a.job:
        d = base / a.job
        line = show(d)
        if not line:
            if (base / 'requests' / f'{a.job}.json').exists(): print(f'{a.job} is waiting for this turn to end.'); return
            sys.exit(f'No job {a.job}.')
        print(line)
        try: print('--- end of log.txt ---\n' + '\n'.join((d / 'log.txt').read_text(encoding='utf-8', errors='replace').splitlines()[-40:]))
        except OSError: pass
        return
    lines = [x for d in sorted(base.glob('j_*'), key=lambda p: p.stat().st_mtime, reverse=True)[:20] if (x := show(d))]
    waiting = sorted(p.stem for p in (base / 'requests').glob('j_*.json')) if (base / 'requests').is_dir() else []
    print('\n'.join(lines + [f'{w}  starts when this turn ends' for w in waiting]) or 'No background jobs.')


def cancel(a, ws):
    if (ws / DIR / 'requests' / f'{a.job}.json').exists():
        (ws / DIR / 'requests' / f'{a.job}.json').unlink(); print(f'{a.job} removed before it started.'); return
    if not (ws / DIR / a.job).is_dir(): sys.exit(f'No job {a.job}.')
    write(ws / DIR / 'requests' / f'{a.job}.cancel', '{}')
    print(f'{a.job} will be cancelled when this turn ends.')


def ask(a, ws):
    io = os.environ.get('PALVERSE_JOB_DIR')
    if not io or not os.environ.get('PALVERSE_JOB_ID'): sys.exit('ask works only inside a background job (started with job.py start).')
    io = Path(io); aid = 'a_' + secrets.token_hex(4); wait = min(30.0, max(1.0, a.wait_minutes))
    answer = io / 'answer.json'
    answer.unlink(missing_ok=True)
    write(io / 'ask.json', json.dumps({'id': aid, 'prompt': a.prompt, 'secret': a.secret, 'wait_minutes': wait, 'asked': time.time()}))
    print(f'Waiting up to {wait:g} min for the person to answer: {a.prompt}', file=sys.stderr, flush=True)
    end = time.time() + wait * 60
    while time.time() < end:
        try: o = json.loads(answer.read_text(encoding='utf-8'))
        except (OSError, ValueError): time.sleep(1); continue
        if not isinstance(o, dict) or o.get('id') != aid: answer.unlink(missing_ok=True); continue
        answer.unlink(missing_ok=True)
        if o.get('cancel'): print('The person skipped this question.', file=sys.stderr); sys.exit(3)
        sys.stdout.write(str(o.get('text') or '') + '\n'); sys.stdout.flush(); return
    (io / 'ask.json').unlink(missing_ok=True)
    print('Nobody answered in time.', file=sys.stderr); sys.exit(2)


def main():
    p = argparse.ArgumentParser(prog='job.py')
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('start'); s.add_argument('--label', default=''); s.add_argument('--max-minutes', type=float, default=120)
    s.add_argument('--cwd'); s.add_argument('command', nargs=argparse.REMAINDER)
    sub.add_parser('status').add_argument('job', nargs='?')
    sub.add_parser('cancel').add_argument('job')
    q = sub.add_parser('ask'); q.add_argument('--prompt', required=True); q.add_argument('--secret', action='store_true')
    q.add_argument('--wait-minutes', type=float, default=10)
    a = p.parse_args()
    if getattr(a, 'job', None) and not (a.job.startswith('j_') and len(a.job) == 14 and a.job[2:].isalnum()): sys.exit('A job id looks like j_0123456789ab.')
    {'start': start, 'status': status, 'cancel': cancel, 'ask': ask}[a.cmd](a, workspace())


if __name__ == '__main__':
    main()
