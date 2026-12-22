# Self-hosting Palverse

Palverse runs as one API container (`api-py/`, FastAPI) in front of MongoDB, serving the built site (`site/`). Everything else is
optional: each feature below stays off, with a clear message in the app, until you give it its settings.
For local development use `docker compose up` (see the README); this page is about a real server.

## The easy way
On a VPS, follow the step-by-step guide: [Install Palverse on a VPS](install-vps.md) (domain, firewall, install, first sign-in).

`curl -fsSL https://raw.githubusercontent.com/divinahub/palverse/main/install.sh | bash` — no options needed: it runs on this computer
at http://localhost:8080. On a server: `--domain team.example.com` (HTTPS), or `--ip` for a quick look over plain http on its IP.
`--port N` picks another port, `--name N` a second install on the same machine, `--update` a new version (data kept).
If it stops, it says why: Docker not running (it tries to start it), the port in use, or an old database from an earlier install.
It downloads the API and agent images made for its exact version from the GitHub Container registry of the repository it was
cloned from (`ghcr.io/<owner>/palverse-api` and `palverse-agent-host`, for Intel/AMD and ARM, published for every commit by
`.github/workflows/images.yml`). It builds them on your
machine instead when they are not published yet, when you changed the code, or with `--build`.

`install.sh` does everything below for you (see the README): Docker, settings in `.env`, secrets in `data/secrets/`, MongoDB with a
generated password, the web app (site build), the API, the agent and Caddy for HTTPS (`docker-compose.prod.yml`). Then:
1. Open the address it prints → `/setup`, enter the setup token, your email, a password and your workspace name.
2. Getting started (in the app): Add a brain → Direct API (one OpenAI or Anthropic key) or Claude Code / Codex (sign in); each has tools, files and skills →
   give it to every agent → say hello.
3. Invite people from Members: each gets a one-time link to set their password.
Sign-in is email + password by default; Google sign-in is optional (`firebase-config.json`). `PV_AUTH=google` turns passwords off.

## The bundle
| service | what |
|---|---|
| `mongo` | MongoDB 7, password from `.env`, not reachable from outside |
| `site` | builds the web app once (`site/assets/office.js`), then exits |
| `api` | the API and the web app, on `PV_HTTP_PORT` (8080). palverse.io's own pages (pricing, early access…) are off: `PV_SITE_PAGES=0` |
| `agent` | the agent host (`sitebuilder/agent-host`): Claude Code and Codex brains, their sign-in, each agent's workspace and skills. Only the API reaches it (`PV_AGENT_TOKEN` in `.env`); its data is the `agent_data` volume |
| `caddy` | HTTPS, only with a domain (`COMPOSE_PROFILES=https`) |

The bundle is the self-hosted edition (`PV_EDITION=self`): one workspace for your team with full permissions (no plan limits; no
platform console, so no new workspaces), and without palverse.io's own features: billing and usage, hiring, departments, and the
administration pages (workspaces, backups, system settings, early access, Remote Agents). Back up the Docker volumes your own way.
The workspace starts with one AI agent, the boss, which you name at setup: it runs things with you, can hire (create) the rest of
your AI team and cannot be fired. `api/bots.json` (fixed agents) is not read in this edition; the dev stack shows one demo agent from it, Alex.

Telegram works on any install: with a domain (https) Telegram calls Palverse (a webhook); on this computer (http://localhost) Palverse
asks Telegram for new messages itself (polling), and switches to the webhook once the install has a domain (README.md, "HTTPS":
set it in `.env`, then `palverse restart`).

The agent runs every turn inside its own container as a non-root user (`RA_SANDBOX_MODE=inplace`): fine for your own team. It is not
a sandbox between workspaces: if you host workspaces for other people, run the agent host with the gVisor sandbox instead
(`sitebuilder/README.md`, "Agent sandbox"). The Website Builder and remote Chrome are not in the bundle yet.

Agents can install skills for your workspace from a chat, including Claude skills from a public GitHub link and whole skill packs
(several skills that share files, e.g. animation skills). A pack's one-time setup (it downloads browsers and npm packages) runs in
the agent container after you approve it in the chat: `docs/agent-skills.md`, "Skills from GitHub" and "Skill packs".

## Start, stop, status
`install.sh` puts a `palverse` command in your PATH (with `--name N` the command is `N`): in `/usr/local/bin` (on Linux with sudo;
on a Mac where that folder belongs to the system it asks first, for your Mac password), else in `~/.local/bin`, which it then adds to
your PATH in `~/.zshrc`, `~/.bash_profile`/`~/.bashrc` or `~/.profile` (open a new terminal). `--yes` never asks: `~/.local/bin`.

| | |
|---|---|
| `palverse start` | start it (and Docker, if it is not running); waits until it answers |
| `palverse stop` | stop it; every account, agent and file is kept |
| `palverse restart` · `palverse status` | `status` exits 0 when it answers, 3 when stopped |
| `palverse logs [api\|mongo\|site\|caddy]` | follow a log |
| `palverse update` | the new version, data kept (`./install.sh --update`) |
| `palverse enable` · `disable` | start at boot: a systemd service on Linux, a login item on a Mac |
| `palverse uninstall` | delete the database, files and images for good (asks you to type the name first) |

On Linux with systemd, `install.sh` makes it a service right away (`/etc/systemd/system/palverse.service`), so these work too:
`sudo systemctl start|stop|restart|status palverse` and `sudo service palverse start|stop`. It starts at boot after Docker.
On a Mac, `install.sh` adds a login item (`~/Library/LaunchAgents/io.palverse.palverse.plist`): when you log in it starts Docker
(Docker Desktop or colima) and Palverse; its log is `data/palverse-start.log`. `palverse disable` turns either off, and `install.sh` then leaves it off.

Without the command, from the install folder: `docker compose -p palverse -f docker-compose.prod.yml up -d` (start) or `down` (stop).

## Docker Compose without install.sh
Write what `install.sh` would, then start it:
```bash
rand() { head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
umask 077
cat > .env <<EOF
PV_NAME=palverse
PV_ORIGINS=http://localhost:8080
PV_BIND=127.0.0.1
PV_HTTP_PORT=8080
MONGO_ROOT_USER=palverse
MONGO_ROOT_PASSWORD=$(rand 40)
PV_SETUP_TOKEN=$(rand 24)
EOF
mkdir -p data/secrets
rand 48 > data/secrets/password.txt; rand 40 > data/secrets/ingest-token.txt; head -c 32 /dev/urandom | base64 > data/secrets/bot-key-enc.key
echo "PV_IMAGES=ghcr.io/<owner>" >> .env; echo "PV_IMAGE_TAG=$(git rev-parse HEAD)" >> .env   # the published images of this version
docker compose -p palverse -f docker-compose.prod.yml pull api agent && docker compose -p palverse -f docker-compose.prod.yml up -d
# or build them here instead:  docker compose -p palverse -f docker-compose.prod.yml up -d --build
```
Then open http://localhost:8080/setup with the `PV_SETUP_TOKEN` from `.env`. Do not change `MONGO_ROOT_PASSWORD` later: the database
keeps the first one. For HTTPS: `PV_ORIGINS=https://your.domain`, `PV_DOMAIN=your.domain`, `COMPOSE_PROFILES=https`.

## By hand: the minimum

1. MongoDB 7 with an app user (`deploy/mongo-init/01-app-user.example.js`), and `MONGO_URL`.
2. A secrets folder (`PV_SECRETS`, mounted read-only at `/secrets`), never in git:
   - `password.txt`: a long random string (it keys the session cookies).
   - `ingest-token.txt`: the master token bots use for `/api/events`.
   - `bot-key-enc.key`: 32 random bytes, base64 (`head -c 32 /dev/urandom | base64`): encrypts stored bot and channel tokens.
3. The runtime folder (`PV_APP`, mounted at `/app`): `api/bots.json`, `api/login.html` and the other `api/*.html`, and your
   `firebase-config.json` (copy `api/firebase-config.example.json`).
4. Settings: `PV_ORIGINS` (your https origin) and `PV_SETUP_TOKEN` (or `PV_OWNER_EMAIL`). See `.env.example` for the rest.
5. Build the site: `cd frontend && ./build.sh`, then serve `site/` at `/site` in the container.
6. A reverse proxy with TLS in front of port 80.

## Sign-in
Google sign-in through Firebase Authentication: create a Firebase project, enable Google sign-in, add your domain to its authorised
domains, and put the web config in `firebase-config.json`. Restrict the web API key to your domain in Google Cloud Console.
`PV_DEV_LOGIN=1` is for localhost only; the API refuses to start with it on any other origin.

## Optional features and what they read

| Feature | Settings / files in `PV_SECRETS` |
|---|---|
| Claude Code / Codex brains, agent sessions | the bundle's `agent` (`PV_AGENT_URL`, `PV_AGENT_TOKEN`), or another agent host: `remote-agents.json` `{"url", "token"}` |
| Website Builder | the full agent host (`sitebuilder/`): `sitebuilder.json` `{"url", "token"}`; on the host: `SB_PUBLIC_IP`, `SB_MONGO_URL` |
| Custom domains for websites | `PV_SITES_IP` (API) and `SB_PUBLIC_IP` (website host) |
| Payments (Stripe) | `stripe.json` (none: mock mode; `{"disabled": true}`: off) — see docs/billing.md |
| File storage on Cloudflare R2 | `r2.json` `{account_id, access_key_id, secret_access_key, bucket}` (none: local folder `PV_FILES_DIR`) |
| Agent mailboxes | `mail/mailboxes.json`, `mail/oauth.json`, `mail/default.json` — see docs/mailboxes.md |
| Public media host | `PV_MEDIA_URL` and a `/media` mount |
| Customer Insights | `insights.json` and the `insights/` service |
| Buffer (social posts) | `buffer.json` |
| Key metrics | `PV_METRICS_FILE` (default `metrics.json`), written by your own metrics job |

## Security notes
- Keep the secrets folder `chmod 700`, files `600`, and back it up separately from the database.
- The agent runs AI sessions with tools (Shell included). In the bundle they run inside the agent container, which only the API can
  reach; for other people's workspaces use the gVisor sandbox (`sitebuilder/README.md`, "Agent sandbox").
- Report vulnerabilities privately (see SECURITY.md), never in a public issue.
