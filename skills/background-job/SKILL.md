---
name: background-job
description: Run a long command (a video render, a large build, export or conversion) as a background job after this turn, instead of inside it, and get a message in this chat when it ends. Use for anything that may take more than about 10 minutes; a turn is stopped after 15 minutes.
---
# Background jobs

A turn is stopped after 15 minutes. Anything that may take longer than about 10 minutes (a full video render, a big build,
export or conversion) never runs inside the turn: start it as a background job.

| Command | Does |
|---|---|
| `python3 {dir}/job.py start --label "Full render, 24 fps" --max-minutes 60 -- <command> [args…]` | Queues the command; prints its job id |
| `python3 {dir}/job.py status [<job id>]` | Your jobs (status, minutes); with an id, also the end of its log |
| `python3 {dir}/job.py cancel <job id>` | Cancels it (when this turn ends) |
| `python3 {dir}/job.py ask --prompt "…" [--secret] [--wait-minutes 10]` | **Inside a job only**: asks the person in this chat, waits, prints the answer |

How it works:
- The job starts **when this turn ends**, in its own sandbox that sees your workspace (and your skills), with the same
  working folder (`--cwd FOLDER` to choose another). It has no internet logins or API keys, and it can only run a command
  your own tools already allow (for example a skill's script, or a program your Shell may run).
- Give the whole command after `--`, as you would type it, without `&&`, `|` or `>`: it is not run by a shell. For several
  steps, put them in a script in your workspace and start the script.
- Its output (stdout and stderr) goes to `palverse-jobs/<job id>/log.txt`; `palverse-jobs/<job id>/status.json` has its state.
- `--max-minutes` is its time limit (default 120, at most 180). Set it to about 1.5× the time you expect.
- One job runs at a time on the agent host; others wait their turn. You may have 3 queued or running.

## A job that needs the person's input (an OTP, a password)

When the command itself must wait for something only the person can give (a sign-in code, a password, a choice), write a
script that runs as the job and calls `ask` at that point, e.g. in Python
`code = subprocess.run(['python3', '{dir}/job.py', 'ask', '--secret', '--prompt', 'Enter the 6-digit code sent to your phone', '--wait-minutes', '10'], capture_output=True, text=True)`
and then `code.stdout.strip()` (exit code 2: nobody answered in time; 3: the person skipped it). Or in a shell script
`CODE=$(python3 {dir}/job.py ask --secret --prompt "…")`. Palverse sends the question to this chat and passes on the person's next
reply to the job only. **You never see the answer**, and you must not try to: never print it, log it, save it in your
workspace or send it anywhere other than the program that needs it. Use `--secret` for anything private (it is deleted from the
chat and blanked out of the log). Ask one thing at a time, in a clear prompt that says what it is for.
For a question that is not secret and needs no waiting program, just ask in your reply instead: the person's answer starts your next turn.

After you start a job: tell the person what is running and about how long it will take (e.g. "Rendering the full 45 seconds
now, about 43 minutes. I'll send the video here when it's done."), then end your reply. Do not wait, sleep or poll for it.

When it ends, Palverse starts a new turn in this chat with a note `[Palverse: your background job … finished …]` (not a message
from the person). Then check the output (`job.py status <id>` shows the end of the log), and send the result: attach the file
with `[[send: path]]` (10 MB at most per file: for a bigger video, first make a smaller copy for the chat, e.g.
`ffmpeg -i film.mp4 -vf scale=-2:720 -crf 28 -preset veryfast film-chat.mp4`, and say where the full-quality file is). If it failed or
timed out, say why in one or two lines and offer the fix.
