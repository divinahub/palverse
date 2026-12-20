# An agent's public folder (public files)

An agent publishes a file from its workspace and gets a permanent public link, `https://palverse.io/f/<random>/<name>`, that
anyone can open without a login: a video or picture for Buffer, a PDF for a customer, a file for another service. Code:
`api-py/public_files.py`; the agent uses the always-on `agent-tools` skill (`manage.py publish PATH`, `files`, `unpublish ID`,
scope `manage`, `/api/agent/manage/files`). Set 2026-12-09.

- Mongo `agent_files`: `id` (`pf_…`), `tenant_id`, `staff`, `name` (as given), `slug` (safe name in the link), `pub` (random part of
  the link), `file` (blobstore `agent_files/…`, private on disk), `size`, `mime`, `created`, `by`, `downloads`, `last_at`.
- Limits: 100 MB a file, 2 GB of public files per workspace. Files stay until removed (agent `unpublish`, or Agent Settings →
  🌐 Public files → 🗑): the link then returns 404.
- Who: publishing and removing need an owner or admin in the chat, or an automation they set up (role `automation`); members
  can only list. The skill tells the agent never to publish private data unless asked for exactly that file.
- Serving (`GET|HEAD /f/<pub>/<slug>`): Starlette `FileResponse`, so range requests work (videos stream; Buffer can fetch).
  Files are served from palverse.io, so only types that cannot run script open inline (images, video, audio, PDF, plain text,
  CSV); everything else (HTML, SVG, scripts, Office, archives) downloads as `application/octet-stream` with `attachment`.
  Always `nosniff`, a sandbox CSP and `no-referrer`. The link's name must match (`/f/<pub>/<other>` is 404).

Tests: `api-py/tests/public_files_test.py`.
