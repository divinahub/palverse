# Workspace: an agent's files

Agent Settings → Files & devices → **Workspace**. The workspace's owner and admins see the files of one agent: a tree of folders,
the open folder, a download for each file, and zip export and import. Agents cannot call it (they have their files already).

## What people can do
- **Browse**: folders first, then files with size and date. Hidden names (starting with `.`) and links are left out everywhere.
- **Download** a file, or a folder as a zip. **Export workspace** gives everything.
- **AGENT.md** in the top folder opens the instructions editor, with its earlier versions. It is listed even before the agent has one.
- **Import** a zip into the open folder. *Keep files that already exist* (the default) adds only new files; *Replace* overwrites
  files with the same name. Files that are not in the zip always stay. A name that is a folder on one side and a file on the
  other is skipped and listed.

## Rules
- An import waits until the agent is not working (423). While the zip is unpacked, new turns of that agent are refused (503).
- Replacing AGENT.md through an import makes a version, as any other change of the instructions (docs/agent-standard.md).
- The agent's chats get one notice: `📁 3 files imported into reports (1 replaced)`.
- Limits: zip 500 MB; unpacked 1 GB and 20,000 files; export 2 GB and 50,000 files; 3 GB of the disk stays free.

## How it works
- `sitebuilder/service/workspace_files.py` (agent host) does all file work. The service runs as root and the agent can write its
  own folder, so every path is opened folder by folder with `O_NOFOLLOW` from a directory handle: a link planted by the agent,
  even in place of `work/` itself, is never followed. Do not add code that opens a workspace path by its name.
- Routes: `/agents/agent/<tenant>/<staff>/workspace`, `/file`, `/export`, `/imports`, `/imports/<id>` (remote_agents.py).
- `api-py/workspace_files.py` (palverse.io) streams them to the browser at `/api/wiring/<staff>/workspace…`. Downloads are always
  attachments with a sandbox policy, so a file never runs on palverse.io.
- Uploads go in pieces of 8 MB (proxies cap a request's size) into `data/workspace-imports`; unfinished ones are removed.
- Deploy the agent host first: an older one answers "not found" to the new section.

## Tests
- `sitebuilder/service/tests/test_workspace_files.py`, `api-py/tests/workspace_files_test.py`
- `frontend/workspace-files.ui.mjs`: the popup against both servers' real code and real files.
