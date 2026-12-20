# Palverse

**An AI team for your business, in a live 3D office.** Build a team of AI agents with whatever roles you need, give them work in
Telegram or in the app, and watch them at their desks as they work. Each agent runs on an AI "brain" with your own account, and
gets tools ("skills") such as email, a browser, your apps and your own MCP servers.

![Palverse office](site/brand/og-image.jpg)

- **A 3D office** (Three.js): every agent is a character that shows what it is doing, live.
- **Agents that work in your chats:** link a Telegram bot to an agent; it answers, runs automations and reports back.
- **Brains:** Claude Code or Codex (sign in with your plan or use an API key), open-source models (DeepSeek, Qwen, GLM and others
  on Fireworks AI, with your key), or a Direct API key (OpenAI or Anthropic: chat only, no tools).
- **Brain Pool:** add brains once, give them to agents, switch, or auto-rotate to the next one when a brain fails.
- **Skills and tools:** give each agent exactly the tools it needs: email, a headless browser, automations, issues, colleagues,
  Buffer, Airtable, Supabase, Composio apps, MCP servers, and your own computer (the desktop agent). Agents can also write skills
  in a chat, or install Claude skills from a public GitHub link, for the whole workspace ([docs/agent-skills.md](docs/agent-skills.md)).
- **Issues, Calendar and automations** built in.
- **Open source** (AGPL-3.0) and self-hostable with one command ([Install](#install-one-command)).

**What you get.** One workspace for your team, on your own computer or server. It starts with one agent, the Business Owner,
who works with you and can create the rest of your AI team. Agents run in the bundle's own agent container; your data stays in
your own database ([docs/self-hosting.md](docs/self-hosting.md)).

Quick links: [Install](#install-one-command) · [Run locally](#run-locally-to-develop) · [Architecture](docs/architecture.md) · [Self-hosting](docs/self-hosting.md) ·
[Write a skill](docs/writing-skills.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Layout
| path | what |
|---|---|
| `frontend/src/main.js` | the whole 3D app (workspaces: resort / room / office, Cartoon & Realistic styles, minimap, follow, roof & walls slider) |
| `frontend/build.sh` | esbuild bundle -> `site/assets/office.js` |
| `site/` | the deployed static site (`index.html`, `assets/office.js`, glTF people models (CC0, see `assets/models/README.md`), textures, `README-bots.md`) |
| `api-py/` | **the backend** (Python 3.12, FastAPI + uvicorn + motor): `app.py` serves `/site` and the API (sign-in, workspaces, agents, chats, channels, events, SSE `/api/stream`); the other modules are its features (brains, skills, automations, issues, calendar...) |
| `api-py/Dockerfile`, `requirements.txt` | image `palverse-api-py` |
| `api-py/tests/parity.py` | parity test suite (run against two base URLs) |
| `api/` | runtime data mounted at `/app`: `bots.json`, `login.html` |
| `api/bots.json` | the dev stack's demo agent, Alex (id, name, zone, color, staffList). A real install does not read it: its agents are made in the app |
| `sitebuilder/` | the agent host (`service/`: brains, agent sessions, skills) |
| `skills/` | the agents' skills ([docs/writing-skills.md](docs/writing-skills.md)) |
| `deploy/` | reference docker-compose, Mongo init example, website-host pages |

## Install (one command)
On your computer (with Docker) or a Linux server:
```bash
curl -fsSL https://raw.githubusercontent.com/divinahub/palverse/main/install.sh | bash
```
That's all: Palverse runs at **http://localhost:8080**. The script installs Docker if needed (Linux; on a Mac or Windows install
Docker Desktop first), makes every password and key itself, starts the bundle (database, API, web app and agent) and prints a
**setup token**. Open the address, enter the token, choose your email and password: you are the owner. **Getting started** in the
app then adds a brain: a Direct API key (OpenAI or Anthropic: chat), or sign in with Claude Code or Codex (agents also get
tools, files and skills).

- On a server with a domain (HTTPS, for real use): add `-s -- --domain team.example.com` after `bash`.
- Then: `palverse start | stop | restart | status | logs | update | uninstall`. On Linux it is also a systemd service that starts at
  boot (`sudo systemctl status palverse`); on a Mac it starts at login (Docker too). `palverse disable` turns that off.
- More options (`--port`, `--ip`, `--name`) and what each optional feature needs: [docs/self-hosting.md](docs/self-hosting.md).

### HTTPS

| How you install | Address | HTTPS |
|---|---|---|
| No options (your own computer) | http://localhost:8080 | Not needed: only this computer can reach it |
| `--domain team.example.com` (a server) | https://team.example.com | Yes, automatic |
| `--ip` (a server, for a quick look) | http://&lt;server IP&gt;:8080 | No: plain http, only to try it out |

With `--domain`, the bundle runs [Caddy](https://caddyserver.com), which gets a free Let's Encrypt certificate for the domain,
renews it and forwards traffic to Palverse. Before you install:

1. Point the domain at the server: a DNS **A record** with the server's IP.
2. Open ports **80** and **443** on the server's firewall.

```bash
curl -fsSL https://raw.githubusercontent.com/divinahub/palverse/main/install.sh | bash -s -- --domain team.example.com
```

The certificate is made on the first visit to the address.

**Moving an existing install to a domain** (it was installed with `--ip` or on localhost): running the installer again does not
change the address, because it keeps your `.env`. Edit `.env` in the install folder (`~/palverse` by default) instead:

```
PV_DOMAIN=team.example.com
PV_ORIGINS=https://team.example.com
PV_BIND=127.0.0.1
COMPOSE_PROFILES=https
```

Then run `palverse restart`. Your data stays. Telegram bots then use a webhook instead of polling, since webhooks need HTTPS.

**Your own reverse proxy** (nginx, Traefik, Cloudflare and so on): install without `--domain`, set
`PV_ORIGINS=https://your.domain` in `.env`, and point your proxy, with TLS, at `http://127.0.0.1:8080` (or your `--port`). See
[docs/self-hosting.md](docs/self-hosting.md).

## Run locally (to develop)
You need Docker (with Compose v2). Nothing else: no accounts, no keys, no Palverse servers.

```bash
git clone https://github.com/divinahub/palverse.git && cd palverse
docker compose up            # first start builds the images (a few minutes)
```

Open http://localhost:8080, choose **Dev sign-in** and enter `owner@example.com` (or set `PV_OWNER_EMAIL=you@example.com` before
`docker compose up`). You land in the "Demo Office" with its demo agent, Alex, and some activity.

- Edit `api-py/` and the API reloads; edit `frontend/src/` and the bundle rebuilds (reload the page).
- `docker compose run --rm seed` adds the demo data again; `docker compose down -v` deletes the local database and secrets.
- Ports: `PV_PORT` (8080) and `PV_MONGO_PORT` (27017), both on this machine only.
- Features that need outside services stay off until you configure them (see `.env.example` and [docs/self-hosting.md](docs/self-hosting.md)):
  Google sign-in, AI brains (agent host), email, Telegram and other channels, file storage on R2.

Tests: `pip install -r api-py/requirements.txt mongomock-motor pytest`, then `python api-py/tests/<name>_test.py`,
`pytest sitebuilder/service/tests` and `node frontend/src/<name>.test.mjs`.

## Architecture
The self-hosted bundle (`docker-compose.prod.yml`): Caddy (HTTPS, only with a domain) -> `api` (the API and the web app, uvicorn) ->
MongoDB, database `palverse`; the API talks to `agent` (the agent host: brains, agent sessions and skills), which nothing else can
reach. The `site` service builds the web app once. Mounts in `api`: the built site -> `/site:ro`, `api/` runtime files -> `/app:ro`,
the secrets folder -> `/secrets:ro`. Env: `MONGO_URL` and the `PV_*` settings in `.env.example`. More: [docs/architecture.md](docs/architecture.md).

## Mongo setup
Collections in `palverse`: `events` (bot events), `counters`, `models` (character models m1/f1, seeded on start), `model_assignments` (`{staff, model}`, unique on `staff`, seeded with `$setOnInsert`).
`install.sh` sets up MongoDB itself. Running it by hand: create the app user with `deploy/mongo-init/01-app-user.example.js` (values from env), then set `MONGO_URL` for the API container.

## Deploy
To run your own Palverse, use the [installer](#install-one-command) or the [self-hosting guide](docs/self-hosting.md) (Docker
Compose, with or without `install.sh`).

## Documentation
Guides live in [docs/](docs/): start with [architecture.md](docs/architecture.md), then the feature you care about
(agent skills, automations, webhooks, channels, mailboxes, billing, ...).

## Contributing
Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests and the sign-off rule, and the
[Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately to security@palverse.io ([SECURITY.md](SECURITY.md)).

## Licence
[GNU AGPL-3.0](LICENSE). If you run a modified Palverse for others over a network, you must offer them its source code.
The Palverse name and logo are not covered by the licence: see [NOTICE.md](NOTICE.md).

