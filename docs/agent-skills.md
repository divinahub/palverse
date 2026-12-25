# Agent skills and permissions

How an agent (staff member) gets abilities beyond its own workspace files. Set 2026-11-30.

| Kind | What it is | Where it is defined | Examples |
|---|---|---|---|
| **Permission** | A raw tool grant | Code: `PERMISSIONS` in `sitebuilder/service/skills.py` | `shell` (root on the agent host) |
| **Role tool** | A tool a role brings, never chosen by hand | Code: `ROLE_TOOLS` | `website` (Website Builder) |
| **Skill** | Instructions + scripts + the exact commands they may run | A folder in the repo's [`skills/`](../skills/README.md) | `remote-chrome`, `email` |

All three are stored the same way: the agent's `staff_wiring.brain.tools` list of ids (Palverse → staff → 🧠 Channel & brain →
Tools for agent, platform owner only).

## Adding a skill

1. Create `skills/<id>/` with `SKILL.md` (standard front matter `name`, `description`), `palverse.json` (the policy, see
   [skills/README.md](../skills/README.md)) and its scripts.
2. `python3 sitebuilder/service/skills.py skills` validates every manifest.
3. `skills/deploy.sh` uploads the folder to the agent host (atomic swap, validated there first). No code change, no restart.
4. Tick it on the agent. A change of tools starts the agent's next conversation fresh (its workspace files stay).

**Retiring a skill.** Remove its folder and deploy. Agents and pool brains that had it lose it by themselves:
`staff_wiring.sweep_tools` runs every 6 hours (`tools_watch`, started with the API) and drops a tool the agent host has not listed
for a whole day. It does nothing when the host did not answer just then or listed far fewer tools than usual, and judges a
workspace's own `ws-` skills only when that workspace's list was read. Until the sweep, a retired tool never blocks a brain switch
(`brain_tools` drops tools that were given before and are gone now).

## How it works

```
repo skills/  ──deploy.sh──►  agent host $SB_HOME/skills/   ◄── skills.py validates and loads (re-read on change)
                                   │
          GET /agents/skills ◄─────┤ catalog: ids, labels, descriptions, risk, grants, hooks (no paths or rules)
          (palverse.io caches 60 s; the settings page and save-time validation use it)
                                   │
 session start / each message ─────┤ skills.policy(tools): --tools, --allowedTools (exact commands + Read of the
   + skill_env (per-turn tokens)   │ skill's own folder), --disallowedTools, a short "# Skills" index in the system
                                   ▼ prompt, and only the env values the enabled skills' grants call for
                             claude -p … (cwd = the agent's work/)
```

- **Progressive disclosure.** The system prompt lists each enabled skill's name, description and SKILL.md path; the agent
  reads SKILL.md only when it uses the skill. Many skills cost a few lines each, not their full instructions.
- **Narrow by construction.** A skill may only use `Bash` and `Read`; its `allow` rules must be exact command prefixes whose
  programs live in its own folder or are declared in `requires`. Invalid manifests are not loaded (`invalid` in the catalog).
- **No secrets on disk for Palverse data.** A skill that needs Palverse data declares a `grant` (today: `mail`). For every turn,
  palverse.io mints a token (`pvs_…`, scopes `mail`, `video`, `image`, `speech`, `automation`, Mongo `skill_tokens`: hash only, TTL ≈ one turn, scoped to the agent's own
  `(tenant, staff)` and that scope) and sends it as `skill_env`; the session gets `PALVERSE_API` and `PALVERSE_TOKEN_MAIL`.
- **MCP skills.** A manifest with `mcp` connects a remote MCP server (HTTP). For each turn the service writes `mcp.json` (0600) in the
  session folder, outside the agent's workspace, with the token read from `secrets/mcp/<secret>.token`, passes it with
  `--mcp-config` (still `--strict-mcp-config`), allows `mcp__<skill id>`, and removes the file when the turn ends. The secrets
  folder is in `PROTECTED_READS`. Rotate a token by replacing the file; no deploy needed.
- **Files in replies.** An agent attaches workspace files with a line `[[send: path]]` in its reply (AGENT_RULES). After the turn the
  agent host copies up to 4 regular files from the agent's own workspace (10 MB each, no links, nothing outside it) to
  `turn-<n>-files/` and returns them with the session (`files`); Palverse removes the lines and sends them on Telegram as photo,
  audio, video or document (`SEND_KINDS` in api-py/staff_wiring.py).
- **Hooks** replace checks of skill names in code: `browse_url` (the one-shot brain turn captures a linked page first),
  `screenshot` (the turn's last screenshot is sent back to the chat).

## The first skills

| Skill | Gives | Depends on |
|---|---|---|
| `remote-chrome` | the real Chrome on the Selenium Grid, every workspace (sandboxed ones too); one instance per workspace at a time (`RA_CHROME_PER_TENANT` on the agent host, default 1), its own Chrome profile per agent; screenshots saved in `work/` | grant `chrome` (`/api/chrome` with a `pvs_` token: api-py/chrome_tool.py → agent host `/agents/chrome?owner=<tenant>`; the Grid login stays in `/opt/selenium-client/.env`). Without a token (console sessions on the host) `chrome.py` runs `/opt/selenium-client/grid_panel.py` |
| `email` | the agent's own Palverse mailbox ([mailboxes.md](mailboxes.md)): list, read, check, draft, send | the mailbox configured for that staff; sending also needs `agent_send_enabled` |
| `buffer` | the Buffer account through Buffer's MCP server (`https://mcp.buffer.com/mcp`): channels, posts, ideas, tags, templates, analytics | `secrets/mcp/buffer.token` on the agent host (Buffer API key) |
| `video-maker` | the workspace's Video Maker: ideas from Customer Insights, saved videos, draft briefs and storyboards (edits only its own drafts), a public MP4 link of a finished render for Buffer. No pictures, voice, render, delete or settings (the owner's call) | Video Maker on; grant `video` (`/api/vm` with a `pvs_` token: `vm_agent_api` in api-py/app.py) |
| `images` | AI pictures with the workspace's Video Maker picture AI (the workspace's own key, billed to that account), saved in the agent's `images/`, each with a public JPEG link (`/api/vm/pi/…`) for Buffer; reference images from the workspace. 40 a day per agent; the skill asks before spending | Video Maker on with pictures set up; grant `image` (`vm_agent_images` in api-py/app.py) |
| `speech` | text to speech with Video Maker's voices (standard free; Premium on the workspace's own ElevenLabs key, 100 clips a day per agent), MP3 in the agent's `audio/` with a 7-day public link (`/api/vm/pa/…`); voices the agent's video drafts (the panel reuses the clips) | Video Maker on; grant `speech` (`vm_agent_speech` in api-py/app.py) |
| `website` | the Website Builder (an app tool of Palverse's own, [tools.md](tools.md)): own websites, edit them in `work/sites/<site>/`, publish after the checks | Website Builder on; one owner agent per website |
| `insights` | Customer Insights' needs and what people asked (`/api/ins/agent/*`); the holder writes its proposals ([tools.md](tools.md)) | Customer Insights on; grant `insights` |
| `transcriber` | transcripts of short public videos (`/api/transcripts/jobs` as an agent) | Video Transcriber on; grant `transcripts` |
| `second-brain` | Markdown notes about the business as plain files: its personal brain (`work/brain/`) and the workspace's shared company folder on the agent host ([agent-brain.md](agent-brain.md)) | ticked per agent like any tool; remote_agents.brain_access allows and mounts the company folder |
| `automations` | its own scheduled tasks (cron or once) that run in the chat they were set up from ([agent-automations.md](agent-automations.md)) | owner/admin in the chat to create, change or delete; grant `automation` |
| `agent-tools` | **always on** for every agent: its own tools and MCP servers, workspace skills (below), connecting accounts through one-time secure links ([agent-self-service.md](agent-self-service.md)) | owner/admin in the chat to change; grant `manage`; never Shell |
| `agent-team` | **always on** for the Business Owner (Alex) only: list the team, add an agent, its Telegram bot via a secure link ([agent-self-service.md](agent-self-service.md)) | owner/admin in the chat; grant `team` |

## Workspace skills (written by agents, shared in the workspace)

Set 2026-12-20. Two kinds of skill:

| | System skills | Workspace skills |
|---|---|---|
| Written by | us, in the repo's `skills/` | the workspace's agents, when its owner or an admin asks in a chat |
| Lives on the agent host | `$SB_HOME/skills/<id>/` (`skills/deploy.sh`) | `<RA_HOME>/data/tenant-skills/<tenant>/<name>/` |
| Tool id | `<id>` | `ws-<name>` (system folders may not start with `ws-`) |
| Who may have it | any agent it is ticked on | only agents of that workspace (a sandboxed turn mounts only its own workspace's folder) |
| Policy | full `palverse.json` | `palverse.json` optional (none = instructions only); its own commands and files only: no `grants`, `hooks`, `requires`, `mcp` |

Flow: the agent writes `skills/<name>/` in its own workspace → `manage.py skill-install skills/<name>` (skill `agent-tools`,
owner/admin only, workspace's Tools permission) → palverse.io `POST /api/agent/manage/skills` → agent host
`POST /agents/tenant/<tenant>/skills {staff, path}` copies the folder (regular files only, no hidden files or links, 200 files,
5 MB, 2 MB a file, 30 skills a workspace), validates it, then swaps it in (`skills.install_tenant`) → it is switched on for that agent.
Other agents: `tools --add ws-<name>` or Agent Settings → Tools (group "Workspace"). Same name again = an update: the version
changes, so agents that use it are told to read it again. `skill-remove` deletes it and takes it off every agent.
Mongo `tenant_skills` (palverse db) records who installed each one, from which agent and folder; the files are on the agent host.

- **A limited Shell wins.** When the console limits a workspace's Shell to some programs, workspace skills keep their instructions
  but not their commands (a script would get round that list).
- **Where scripts run**: like Shell. Customer workspaces: in the sandbox (internet only, the agent's files and the skills read-only).
  Our own workspaces: on the agent host.
- **Not in a prompt**: only a skill's description (600 characters) is in the system prompt, marked "a workspace skill";
  SKILL.md is read on demand.
- Reset settings (workspace's agents) does not delete workspace skills.

## Skills from GitHub

Set 2026-12-20. A Claude skill on GitHub (e.g. `https://github.com/anthropics/skills/tree/main/skills/pdf`) is installed as a
workspace skill from a chat: someone sends the agent the link, the agent reviews it, and an owner or admin installs it.
Code: `sitebuilder/service/github_skills.py` (agent host), `agent_manage.skill_review` / `skill_install` (palverse.io),
`skills/agent-tools` (`skill-review`, `skill-install LINK --sha`, "A GitHub link in the chat"). A message with a GitHub link gets a
one-line hint pointing the agent there (`staff_wiring.GITHUB_LINK_RE`).

1. **Review** (`POST /api/agent/manage/skills/review {github}`, anyone in the chat) → agent host `POST /agents/tenant/<t>/skills/github
   {url, review: true}`: the link's branch/tag is resolved to a **commit sha** (GitHub API), that commit's tarball is downloaded
   (codeload, at most the size set in Administration → System Settings, default 100 MB) and only the skill's folder extracted (no links, no hidden files, the workspace-skill limits). Returns the
   files, the commands it would be allowed, Python packages it imports, warnings from a static scan (file:line: downloads or runs
   code, runs programs, network, secrets/outside files, "ignore your rules" text, hidden content), the source, and for an
   update the files added/changed/removed. Nothing is installed. A folder of several skills returns `choices` (a link per skill).
2. **Install** (`POST /api/agent/manage/skills {github, sha}`, owner/admin) → the host downloads **that sha** again (refused with 409
   when the link now resolves to another commit: review again), writes a `palverse.json` when the skill has none (only its own
   `.py` and executable scripts: `Bash(python3 {dir}/scripts/x.py:*)`, never grants; plus `source`), and installs it like a
   workspace skill. `tenant_skills` keeps the source (`github`, `path`, `sha`, `url`).
3. The agent installs without asking again when an owner/admin asked and the review has no warnings; otherwise after a "yes".

- Public repositories only. `RA_GITHUB_TOKEN` or `$SB_HOME/secrets/github.token` on the agent host raises GitHub's rate limit
  (60 lookups an hour per IP without it); downloads from codeload are not limited.
- Packages are never installed: the review and the install say which ones the scripts import (e.g. pypdf). In a customer sandbox
  they work only if the sandbox image has them.
- Updates only on request: send the link again; the review shows what changed.
- Deploy: `ops/skills/deploy.sh --with-service` ships `github_skills.py` with `skills.py` and `remote_agents.py`.

## Skill packs

Set 2026-12-20. Many skill repos (e.g. `artemnovitckii/claude-animation-skills`) hold several skills that share files outside
their own folders (`skills/<name>/` + a `kit/` they reach with `../../kit`) and need a one-time setup that downloads things
(npm packages, Playwright's Chromium, HyperFrames). Installed one by one they cannot work, so a repo (or folder) of several
skills is installed **whole, as a pack**:

- **Review** of such a link returns `pack` (its skills, `shared` folders, `setup_candidates`, warnings and packages of all files)
  plus `choices` (one link per skill, to install one alone).
- **Install** `skill-install LINK --sha SHA --pack` → agent host `POST /agents/tenant/<t>/skills/github {pack: true}`
  (`github_skills.fetch_pack`, `skills.install_pack`): the folder is copied to `tenant-skills/<t>/_packs/<pack>/` with its layout,
  each skill folder gets a generated `palverse.json`, the record `_packs/<pack>.json` lists the skills (`ws-<name>`), its source
  and setup state. Single skills with the same names are replaced (they lacked the shared files). Limits: 3000 files, 60 MB,
  25 MB a file, 3 packs and 40 skills a workspace. All its skills are switched on for the agent that installed it.
- **Setup** `skill-setup PACK SCRIPT [ARGS]` (owner/admin, after the agent showed what the script does) →
  `POST /agents/tenant/<t>/packs/<pack>/setup`: runs `bash SCRIPT` in a gVisor container of the sandbox image with the pack
  folder writable, internet (palverse-agents network), 1 CPU, `RA_PACK_SETUP_MEMORY` (1500m), `RA_PACK_SETUP_TIMEOUT` (25 min),
  one setup at a time on the host, refused below `RA_PACK_SETUP_MIN_FREE_GB` (5) free. Downloads go into the pack: caches and
  browsers in `.cache` (`skills.PACK_ENV`: `PLAYWRIGHT_BROWSERS_PATH`, `npm_config_cache`,
  `PUPPETEER_CACHE_DIR`), node_modules where the script puts them. Afterwards the pack is root-owned again; `.cache` stays the
  sandbox user's. Log: `_packs/<pack>.setup.log` (`skill-setup-status`). A restart marks a running setup failed.
- **Home cache and /tmp**: tools that ignore those variables and cache in the home folder (HyperFrames downloads its own Chrome
  into `~/.cache/hyperframes`) get the workspace's `_packs/.home-cache`, mounted at `/home/agent/.cache` in its setups and in
  every sandboxed turn of a workspace with packs (the sandbox's home is in memory, 256 MB, and wiped after each turn). Such
  turns also get a disk-backed `/tmp` (`<session>/tmp-<turn>`, removed after the turn) instead of the 256 MB in-memory one:
  renders write large temporary files and HyperFrames refuses to start with less than 1 GB free.
- **Turns**: a pack's skill may read its whole pack, gets `PACK_ENV`, and its prompt line says never to run setup itself. The
  sandbox mounts the workspace's skills read-only and each pack's `.cache` writable over it.
- **Update**: install the same link again: the pack is swapped in, `.cache` kept, setup state `needed` (run it again).
- **Remove** `skill-remove-pack PACK`: the pack, its record, log and downloads; its skills are taken off every agent.
- Mongo `tenant_skill_packs`: who installed each pack, its source and setup runs.

The sandbox image (`sitebuilder/agent-image/Dockerfile`) carries Chromium's system libraries (Playwright `install-deps`), Pillow,
numpy and Noto fonts for such packs; the browser itself comes with each pack's setup. Measured on the agent host (1 vCPU, 3 GB at the time; it now has 2 vCPU, 8 GB)
with claude-animation-skills: setup 80 s and 1.8 GB in `.cache` (Chromium + headless shell + HyperFrames).

**In the self-hosted bundle** (`RA_SANDBOX_MODE=inplace`: turns run in the agent container as user 10001, no Docker inside) the
setup runs there too, through `sandbox_inplace.py` (`bash SCRIPT` in the pack folder, its own process group, killed at the
timeout; no memory limit of its own). Nothing is chowned, so the pack is not made read-only again: in the bundle the agents of an
install are trusted alike. A pack workspace's kept `~/.cache` and per-turn `/tmp` reach the runner as `RA_INPLACE_CACHE` (linked
in as `$HOME/.cache`) and `RA_INPLACE_TMP` (`TMPDIR`), never the program. The bundle image
(`sitebuilder/agent-host/Dockerfile`) has the same Pillow, numpy and fonts; Chromium's libraries come with its Playwright.

## Background jobs

A turn is stopped after 15 minutes (`TURN_TIMEOUT`, and Palverse waits 16: `RUN_TIMEOUT`), and its sandbox container is removed
when it ends, so a 45-minute video render cannot run in a turn. The `background-job` skill runs it after the turn instead:

1. In its turn the agent runs `job.py start --label … --max-minutes N -- <command…>`, which only writes
   `palverse-jobs/requests/<id>.json` in its workspace, tells the person what is running, and ends its reply.
2. When the turn ends, the agent host (`remote_agents.py` `pickup_jobs`) checks each request and keeps it on the host (`JobStore`: `data/remote-agents/_jobs-db/<id>.json`).
   A job may only run a command the agent could run itself (`job_allowed`: its Shell limit and its skills' Bash rules), in a
   folder of its workspace, and an agent may have at most 3 queued or running. A refused request is kept with the reason. The
   turn's session lists the new jobs (`session.jobs`).
3. `run_job` runs it in its own sandbox container `rj-<id>`: the agent's folder, its skills, its packs' `~/.cache` and a disk
   `/tmp`, **no** brain login, API key, skill token or MCP config. Only the packs' cache variables are passed. Its output goes to
   `palverse-jobs/<id>/log.txt`, and its state to `status.json` (`job.py status`). It is stopped at its `--max-minutes` (at most
   `RA_JOB_MAX_S`, default 3 h). `RA_MAX_JOBS` jobs run at once (default 1; the others wait). Each has `RA_JOB_CPUS`
   (default 1) and `RA_JOB_MEMORY` (default `RA_PACK_TURN_MEMORY`).
4. Palverse (`staff_wiring.py`) keeps each job in `staff_bg_jobs`, and `jobs_watch` asks `GET /agents/jobs/<id>` every 30 s. When
   the job ends, `resume_turn` starts the agent's next turn in that chat with how it ended and the end of its log, so the
   agent sends the result. If the chat stays busy, a short line says it ended. A cancelled job starts no turn.

**A job that waits for the person** (an OTP, a password, a choice): the job's own program runs `job.py ask --prompt … [--secret]
[--wait-minutes N]` (at most 30). That writes `ask.json` in the job's private folder `data/remote-agents/_jobs/<id>/io`. The folder
is mounted only into the job (`/palverse-job`, `$PALVERSE_JOB_DIR`), never into the agent's workspace or turns. The job is then
`waiting_input`, and `GET /agents/jobs/<id>` returns the question. Palverse (`check_jobs` → `job_question`) asks the chat once,
and only one question per chat at a time. The chat's next message, or `/cancel`, goes to `POST /agents/jobs/<id>/input` instead of
to the agent (`inbound` → `job_answer`). The host writes it as `answer.json` (0600, the sandbox user's), and `ask` prints it to the
program that called it.
- A secret answer is deleted from the Telegram chat (`deleteMessage`) and shows as `••••` in the in-app chat. It never enters
  the chat log, the agent's prompt or its workspace.
- The host blanks it out of the job's log (`job_secrets`, in memory only).
- A question nobody answers in time ends the wait (`ask` exits 2), and the chat hears it expired. Exit 3 means the person skipped it.

The agent writes the job's program, so these rules keep secrets out of Palverse's paths, but they cannot stop a program written
to pass a secret on. The skill forbids that, and a job may still only run what the agent's tools allow. Chrome sign-ins keep
using `chrome_hold`.

`/jobs` in a chat lists its jobs. `/stop` also stops them (`POST /agents/jobs/<id>/stop`), and so does `job.py cancel`. A restart
of the agent host marks running jobs failed ("start it again"); queued jobs start at the next check.

## Remote Chrome through a proxy

The agent chooses a proxy per Chrome instance: `chrome.py new --proxy host:port[:user:password]`, or `--proxy-file FILE`, which
takes a random line of a workspace file (`--pick N` for line N). It stays on that proxy until it is started with another one or
with `--no-proxy`. A plain `new` reuses the instance as it is. Only HTTP proxies (CONNECT) are supported, not SOCKS.

Chrome cannot send a proxy login, so the agent host (`remote_agents.py` `ProxyRelay`) opens a relay for each such instance on
`RA_PROXY_RELAY_HOST` (default `SB_PUBLIC_IP`), on a port of `RA_PROXY_PORTS` (default `18100-18149`). Chrome on the Grid server
uses `--proxy-server=<relay>`, with QUIC, DNS prefetch and non-proxied WebRTC off, so nothing goes around it. The relay:
- accepts connections only from the Grid server's address (from `SELENIUM_URL`, or `RA_PROXY_ALLOW`);
- adds `Proxy-Authorization` to each connection and sends it to the proxy's address, which was checked to be public and pinned
  when the instance started.

The login stays in the relay's memory. It never reaches the Grid server, Chrome, the database (only `host:port` is kept, on the
Chrome tag) or the logs. The relay ends when the instance is closed or the Grid times it out. A restart of the service ends all
relays: their instances are closed at the next Chrome request, and `new` starts a fresh one. The firewall opens the port range to the Grid server only:
`ufw allow from <grid ip> to any port 18100:18149 proto tcp`. A paired computer's Chrome has no proxy support.

## Recovery

Everything needed to rebuild skills is in git: `skills/` (manifests, instructions, scripts) and the service code. On a new or
broken agent host: deploy the service (sitebuilder/README.md → Deploy), then `skills/deploy.sh`. Mailbox passwords stay on the
palverse.io host (`$PV_SECRETS/mail/`), never on the agent host. MCP tokens (`secrets/mcp/*.token`) are not in git: re-enter them from the
service's account (Buffer: Settings → API) after rebuilding a host.
