# Palverse desktop agent protocol (v1)

The desktop agent (`palverse_agent.py`) is a separate program: it shares no code with Palverse and only speaks this HTTPS
protocol to `https://palverse.io` (server side: `api-py/devices.py`). Every request sends `X-Palverse-Protocol: 1` and, after
pairing, `Authorization: Bearer pvd_…` (the computer's own token; Palverse keeps only its SHA-256).

| Request | Body | Answer |
|---|---|---|
| `POST /api/device/pair` | `{code, name, os, version}` (code from Agent Settings → Computers, 15 min, one use) | `201 {token, device}` |
| `POST /api/device/hello` | `{version, mode, os, service?, local_chrome?, local_brains?}` | `200 {device}` · `401` = removed: pair again |
| `GET /api/device/next` | – (held up to 25 s) | `200 {job: {id, kind, args, staff_name, by, summary, deadline}}` or `204` (nothing to do) |
| `POST /api/device/jobs/<id>` | `{status: done\|failed\|denied, result, error}` | `200` |

Job kinds (`args` → `result`):

| kind | args | result |
|---|---|---|
| `info` | – | `{os, host, user, folders, mode, version}` (never asks) |
| `run` | `{command, timeout ≤ 300}` | `{exit, stdout, stderr, cwd}` (zsh on macOS and cmd.exe on Windows, starting in the first allowed folder; output cut to 100,000 chars) |
| `ls` | `{path}` | `{path, entries: [{name, dir, size, modified}]}` (inside the allowed folders, 500 entries) |
| `read` | `{path}` | `{path, name, size, data: base64}` (inside the allowed folders, 10 MB) |
| `write` | `{path, data: base64, overwrite}` | `{path, size}` (inside the allowed folders) |
| `screenshot` | – | `{name, size, data: base64 PNG, width, height, scale, mouse, app}` (macOS points with Screen Recording permission, Windows primary-display pixels in the native app) |
| `screen` | – | `{width, height, scale, mouse: [x, y], app}` |
| `click` | `{x, y, button: left\|right, double}` | `{clicked, button, double}` (from the top-left of the primary display, in macOS points or Windows pixels. macOS needs Accessibility) |
| `move` | `{x, y}` | `{moved}` |
| `drag` | `{x, y, x2, y2}` | `{dragged}` |
| `scroll` | `{dy, dx, x?, y?}` (lines; dy > 0 = up) | `{scrolled}` |
| `type` | `{text}` (2,000 chars) | `{typed}` |
| `key` | `{keys: "cmd+shift+t"}` (Windows: `cmd` = Ctrl, `win` = the Windows key) | `{pressed}` |
| `chrome_fetch` | `{url, screenshot?}` | `{url, title, text, data?: base64 PNG}` (Remote Chrome service) |
| `open` | `{app}` or `{url: http(s)}` | `{opened, app}` |

The macOS and Windows app dialogs offer **Deny / Allow once / Allow N min** (N = 10, or `session MINUTES` on the computer): after "Allow N min" that agent's
actions of every kind run without asking for N minutes; the mouse in the top-left corner of the screen ends it (the next action asks again).

The person decides on the computer: `mode ask` (default) shows a dialog before every action (Allow / Deny; no answer in 2 minutes
= Deny); `mode auto` runs actions without asking and shows a notification. Folders agents may read and write: `folders add PATH`.
A new job kind must be added here, in `devices.KINDS` and in the agent; an older agent answers `failed: unknown action`.

The headless worker (`run --headless`; a Linux service, or the Windows command line in the background) uses the same protocol for `info`, `run`, `ls`, `read`, and `write`.
It denies desktop jobs and requires `mode auto` for all supported jobs except `info`.

A browser worker advertises `service: "remote-chrome"` in hello. The job API accepts `chrome_fetch` only for
that service and rejects other actions on its device except `info`. The worker also enforces the same job
restriction and requires `mode auto` to capture pages.

Desktop workers advertise optional `local_chrome` and `local_brains` (an array of `{id, type, name}`). The server derives the
workspace from the paired device token. Local capability jobs carry a Unix millisecond deadline. `local_brain` supplies the
instance ID and prompt, and returns a reply. `local_chrome` supplies a server-derived profile, method, path, and body, and
returns the browser operation result. Both use the normal job result endpoint. Provider credentials and browser profiles are
local data and are never included in the advertisement.
