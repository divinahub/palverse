# Computers: agents on a person's own Mac (desktop agent)

A workspace's agents can use the person's own computer with their permission. Two separate parts:

- **The desktop agent** (`desktop-agent/`): a standalone program the person runs (no Palverse code inside; Python standard library;
  macOS first). Its protocol: [desktop-agent/PROTOCOL.md](../desktop-agent/PROTOCOL.md); use and release: its README. Served at
  `https://palverse.io/download/palverse_agent.py` (no login; the deploy script copies it with the site).
- **Palverse** (`api-py/devices.py`): pairing, the computer's endpoints, the agents' API and Agent Settings → Capabilities →
  💻 Computers. Skill `skills/desktop` (always on; grant `desktop`, so the agent host's `GRANTS` must include it).

Set 2026-12-10.

## View or control a paired desktop

The workspace owner can open **Computers ? Open desktop** from the workspace menu or Agent Settings. Choose an
online Windows or macOS computer running the desktop app. Headless services and Remote Chrome have no desktop view.
The computer's local approval settings still apply. In Ask mode the person at the computer can choose a timed
approval for continuous viewing. A one-time approval covers just one action, including a single screenshot.

The viewer starts in view-only mode. Windows Agent 0.9.7 and later can switch to direct WebRTC video after the
first image. The footer shows WebRTC when connected. In Snapshot mode the time beside the resolution measures the
last screen request including capture and transfer. Large displays and slow uploads can
produce visible delays. Choose **Take control** and click the screen to send mouse actions and keystrokes. For text
from the clipboard use the text field and **Send**. Browser and operating system shortcuts may stay on your own computer.
Use **Send Esc** for remote Escape. Press **Esc** or **Release control** to keep watching without sending input.
Disconnecting or hiding the tab ends the viewer. Actions already delivered to the computer may finish.

Each viewer is scoped to the signed-in owner, workspace and device. Only one viewer can connect at once.
A disconnected browser's lease expires after 65 seconds without requests. The server removes temporary screen
and input jobs after each response and uses a TTL for interrupted requests. They are separate from agent activity
history. Viewing does not grant an AI agent access to the computer.

## Screenshot and CLI (workspace owner)

Each computer in **Computers** has icon actions: Rename, Screenshot, CLI, Desktop, Pause/Resume and Delete. Screenshot, CLI and
Desktop are for the signed-in workspace owner only, and they don't give any AI agent access to the computer.

- **Screenshot** asks the Windows or macOS app for one screen image. You can view it or download it.
- **CLI** starts in the first allowed folder. The browser sends a command only on Enter or Run. Shift+Enter adds a line.
  The paired Linux headless service from 0.9.8 advertises session support. Each open terminal gets its own sh process
  on first submission. Working directory, shell variables and functions survive until exit, close, command timeout,
  agent disconnect or 10 minutes of inactivity. Up to four sessions can be open. Closing queues cleanup after any active
  command. A lost session rejects further commands until reopened. Output arrives on completion, with no interactive stdin.
- Older Linux services, macOS zsh and Windows PowerShell start a new shell per command and restore the last reported
  directory. Windows uses encoded PowerShell and the combined script must fit the Windows command line limit.
- Each submitted command uses the existing authenticated owner action queue. The terminal ID is scoped to the owner,
  workspace and device. Ask mode still requires approval. Session jobs expire after 30 seconds in the queue and
  result requests can wait up to 10 seconds. The per-command runtime limit is 30 seconds, 2 minutes or 5 minutes.
  Returned output is removed after retrieval. Command summaries remain in the 30-day activity log.
- **Off by default for every workspace.** The Palverse admin turns them on per workspace in the platform console, under
  Permissions → Computers: **Remote Desktop & screenshots** (Desktop and Screenshot) and **Command line (CLI)**
  (`tenant_admin.COMPUTERS`, stored in the tenant's `perms.computers`). The switches don't affect agents using the `desktop` skill.

## Flow

1. Agent Settings → Computers → **Add a computer**: a one-time code (15 min, `device_pair_codes`) for this agent.
2. `python3 palverse_agent.py pair CODE` → a computer token `pvd_…` (Mongo `devices` keeps its hash; the program keeps it in
   `~/Library/Application Support/Palverse Agent/config.json`, 0600). `python3 palverse_agent.py` then long-polls
   `/api/device/next` (25 s); nothing listens on the computer.
3. The agent (`desktop.py run|ls|get|put|screenshot|info`, scope `desktop`, owner/admin in the chat or their automation) queues a
   job (`device_jobs`, 30 days); the computer shows a dialog (Allow / Deny, 2 minutes = Deny) unless `mode auto`, runs it and
   posts the result; the agent waits for it (up to 5 minutes, then polls).
4. Files stay inside the folders allowed on the computer (default `~/Palverse`); commands run there (zsh). File bytes are not kept in
   the job log. Pause, allow per agent, remove (the token stops working) in Agent Settings; Ctrl+C on the computer = offline.

Tests: `api-py/tests/devices_test.py`, `desktop-agent/test_agent.py`.

## Local Brains and Remote Chrome

In the paired macOS or Windows app, open **Settings → Local execution**. Native settings communicate with the bundled agent over private process pipes. Pairing chooses which workspace receives the capabilities.

- **Brains.** Install the Codex or Claude Code CLI on the computer, then add a named Brain in Palverse Agent. Run the
  provider sign-in from the Brain’s **Sign in** button. Each instance uses a separate local CLI sign-in. The Brain appears automatically in
  that workspace's Brain pool and can be selected by any agent in it. The oldest registered local Brain is the default for agents
  without an explicit Brain. Local Brains run text turns without shell, files, or hosted tool sessions.
- **Remote Chrome.** Install Google Chrome. Palverse Agent finds or downloads a matching ChromeDriver when enabled on macOS or Windows. Local Chrome starts disabled. Enable it locally to route the workspace's Remote Chrome skill to that computer. If several computers
  enable it, the first paired computer takes precedence. Owner, admin, and automation turns with the Chrome skill can use it.
  Chrome opens a visible window with a dedicated profile for each agent. Sign in there to reuse that account on later turns.
  The browser closes after five minutes without an operation and keeps its profile on disk.
- The workspace's normal hosted Chrome remains available when no computer has enabled local Chrome. An enabled but paused or
  offline local computer reports unavailable. Brain registration only sends provider, name, and instance ID. The paired agent
  receives prompts and browser jobs and returns replies or browser results through Palverse. CLI logins and browser profiles stay
  on the computer. Removing a local Brain revokes its workspace registration without deleting its local sign-in files.
