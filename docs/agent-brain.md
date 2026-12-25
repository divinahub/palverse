# Second brain: personal and company notes

The `second-brain` skill gives an agent Markdown notes about the workspace's business: clients, products, prices, people,
decisions, how things are done. Set 2026-12-24; plain files on the agent host since the second version (the same day).

- **Personal brain**: `work/brain/` in the agent's own workspace. Only that agent reaches it; owners and admins see it in Agent
  Settings → Files & devices → Workspace, and it is part of the workspace export.
- **Company brain**: `<data>/company-brains/<tenant>/` on the agent host (`/opt/palverse-sitebuilder/data/company-brains/…`). One per
  workspace, read and written by every agent of that workspace that has the skill. SKILL.md tells the agent to write there only when
  a person asks or agrees.
  Owners and admins see it in Agent Settings → Files & devices → **Company brain** (the same in every agent's settings): browse,
  open and edit a note, New note, rename, delete, download a note or a folder, export all notes as a zip. No zip import. A save
  sends the mtime the note was opened with: if an agent wrote the note meanwhile, the save is refused (409) and nothing is lost.
- **Default brain**: personal, unless the agent's AGENT.md says `Default brain: company` (the agent writes that line when the owner
  or an admin tells it to).

The skill is a normal tool: tick it in Agent Settings → Tools, or ask the agent (`manage.py tools --add second-brain`, owner or
admin in the chat). Off: the turn gets no access to the company folder and no brief; the notes stay.

## How a turn reaches the files

`sitebuilder/service/remote_agents.py` (`BRAIN_SKILL`, `brain_access`, `brain_brief`): for an agent with the skill, each turn
- creates `work/brain/` and the company folder when missing;
- Claude: `--add-dir <company>` and allow rules `Read|Glob|Grep|Edit|Write(/<company>/**)`; sandboxed turns and Codex turns also
  mount the company folder writable at the same path (handed to the sandbox user first, like the agent's own folder);
- adds a short "Second brain" section with both paths to the agent's instructions.
The agent then uses its own file tools; there is no script and no Palverse API for it. Another workspace's company folder is never
allowed or mounted.


Company brain tab: `sitebuilder/service/workspace_files.py` (`Folder`: the folder itself, no `work/`, no AGENT.md rules; the same
`O_NOFOLLOW` walk), routes `/agents/tenant/<tenant>/company-brain` (`/file`, `/export`, `/text`, `/rename`, `/delete`) in
`remote_agents.py`, `/api/wiring/_/company-brain…` (owner/admin, people only) through `api-py/workspace_files.py`, and
`frontend/src/workspacefiles.js` (kind `brain`). Deploy the agent host first: an older one answers "needs an update".

Deploy: `ops/skills/deploy.sh --with-service` (agent host). Tests: `sitebuilder/service/tests/test_remote_agents.py`
(`test_brain_instance_tool_policy`), `api-py/tests/agent_brain_test.py` (the old API, until it is removed).
Company brain tab: `sitebuilder/service/tests/test_workspace_files.py` (`test_company_brain_*`, `test_save_refused_when_changed_since_opened`),
`api-py/tests/workspace_files_test.py`, `frontend/company-brain.ui.mjs`.
