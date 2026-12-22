#!/usr/bin/env bash
# Palverse installer: one command, on a fresh Linux server or on your own computer (with Docker).
#
#   curl -fsSL https://raw.githubusercontent.com/divinahub/palverse/main/install.sh | bash                      # this computer: http://localhost:8080
#   curl -fsSL https://raw.githubusercontent.com/divinahub/palverse/main/install.sh | bash -s -- --domain team.example.com   # a server, HTTPS
#   ./install.sh --update                                                                                      # new version, same data
#
# It installs Docker if needed (Linux), downloads Palverse, makes every password and key itself, starts MongoDB, the API and (with
# a domain) HTTPS, then prints the address and a one-time setup token. Open the address, enter the token, choose your email and
# password: you are the owner. The rest is guided in the app (connect an AI, say hello to your team).
# Options (none needed: the default is this computer, http://localhost:8080):
#   --domain NAME  a server with HTTPS (DNS for NAME pointing here, ports 80/443 open)
#   --ip           a server without a domain: plain http on its IP address (for a quick look; use a domain for real use)
#   --port N       another port (default 8080) · --name N  a second, separate install on the same machine (default palverse)
#   --dir PATH     where to download (default ~/palverse) · --update  get the new version, keep the data
#   --build        build the API and agent images here instead of downloading them (done anyway when you changed the code)
set -euo pipefail

REPO_URL=${PV_REPO:-https://github.com/divinahub/palverse.git}
DIR=${PV_DIR:-$HOME/palverse}; DOMAIN=""; PORT=8080; UPDATE=0; YES=0; USE_IP=0; NAME=""; BUILD=${PV_BUILD:-0}
while [ $# -gt 0 ]; do case "$1" in
  --domain) DOMAIN=${2:-}; shift 2 ;; --port) PORT=${2:-8080}; shift 2 ;; --dir) DIR=${2:-}; shift 2 ;; --ip) USE_IP=1; shift ;;
  --name) NAME=${2:-}; shift 2 ;; --update) UPDATE=1; shift ;; --build) BUILD=1; shift ;; --yes|-y) YES=1; shift ;; -h|--help) sed -n 2,18p "$0" 2>/dev/null || true; exit 0 ;;
  *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;; esac; done

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31mError:\033[0m %s\n' "$*" >&2; exit 1; }
rand() { head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "${1:-32}"; }
SUDO=""; [ "$(uname -s)" = Linux ] && [ "$(id -u)" != 0 ] && command -v sudo >/dev/null && SUDO=sudo  # a Mac never needs sudo for Docker

# 1. Docker
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  if [ "$(uname -s)" = Linux ]; then
    say "Installing Docker (get.docker.com)..."
    curl -fsSL https://get.docker.com | $SUDO sh
  else die "Install Docker Desktop first (https://www.docker.com/products/docker-desktop/), start it, then run this again."; fi
fi
# Docker not answering: start it (Docker Desktop or colima on a Mac, the service on Linux) and wait. sudo only on Linux.
docker_up() { $DOCKER info >/dev/null 2>&1; }
wait_docker() { for _ in $(seq 1 "${1:-60}"); do docker_up && return 0; sleep 3; done; return 1; }
DOCKER="docker"
if [ "$(uname -s)" = Linux ] && ! docker info >/dev/null 2>&1 && [ -n "$SUDO" ] && $SUDO docker info >/dev/null 2>&1; then DOCKER="$SUDO docker"; fi
if ! docker_up; then
  if [ "$(uname -s)" = Darwin ]; then
    if [ -d /Applications/Docker.app ] || [ -d "$HOME/Applications/Docker.app" ]; then
      say "Starting Docker Desktop (this can take a minute)..."; open -a Docker || true; wait_docker 60 || true
    fi
    CTX=$(docker context show 2>/dev/null || true)  # colima-NAME: the colima profile Docker was last using; start that one first
    if ! docker_up && command -v colima >/dev/null && [[ "$CTX" == colima-* ]] && [ -d "$HOME/.colima/${CTX#colima-}" ]; then
      say "Starting colima (profile ${CTX#colima-})..."; colima start --profile "${CTX#colima-}" || true; wait_docker 10 || true
    fi
    if ! docker_up && command -v colima >/dev/null; then
      say "Starting colima..."; colima start || true; wait_docker 10 || true
      if ! docker_up; then  # the default profile is stuck (it can say "already running" with no Docker inside): a separate fresh one
        say "colima's default profile is not answering: starting a separate profile 'palverse' (your default profile is left as it is)..."
        colima start --profile palverse --vm-type vz --cpu 2 --memory 4 || true
        docker context use colima-palverse >/dev/null 2>&1 || true; wait_docker 20 || true
      fi
    fi
    docker_up || die "Docker is not running and could not be started. Open Docker Desktop (or run: colima start), wait until it says it is running, then run ./install.sh again."
  else
    say "Starting the Docker service..."; $SUDO systemctl start docker 2>/dev/null || $SUDO service docker start 2>/dev/null || true
    wait_docker 20 || die "Docker is not running and could not be started. Check: $SUDO systemctl status docker"
  fi
fi
command -v git >/dev/null || { [ "$(uname -s)" = Linux ] && { say "Installing git..."; ($SUDO apt-get update -qq && $SUDO apt-get install -yqq git) || $SUDO yum install -y git; }; }
command -v git >/dev/null || die "Install git first, then run this again."

# 2. The code
if [ -f docker-compose.prod.yml ] && [ -d api-py ]; then DIR=$PWD
elif [ -d "$DIR/.git" ]; then cd "$DIR"
else say "Downloading Palverse to $DIR..."; git clone --depth 1 "$REPO_URL" "$DIR"; fi
cd "$DIR"
if [ $UPDATE = 1 ]; then say "Updating the code..."; git pull --ff-only; fi

# A login helper Docker's config names but that is not installed (often left by Docker Desktop: "credsStore": "desktop") breaks even
# public image pulls. Then Palverse uses its own Docker config for this run: same Docker (DOCKER_HOST), same plugins, no helper.
# Your ~/.docker/config.json is not changed.
CFGDIR=${DOCKER_CONFIG:-$HOME/.docker}
STORE=$( { sed -n 's/.*"credsStore" *: *"\([^"]*\)".*/\1/p' "$CFGDIR/config.json" 2>/dev/null || true; } | head -1)  # no Docker config at all: fine
if [ -n "$STORE" ] && ! command -v "docker-credential-$STORE" >/dev/null; then
  HOST=$($DOCKER context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null || true)
  NEWCFG="$DIR/data/docker-config"; mkdir -p "$NEWCFG"
  [ -e "$NEWCFG/cli-plugins" ] || [ ! -d "$CFGDIR/cli-plugins" ] || ln -s "$CFGDIR/cli-plugins" "$NEWCFG/cli-plugins"
  printf '{"cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins", "/usr/local/lib/docker/cli-plugins", "/usr/libexec/docker/cli-plugins"]}\n' > "$NEWCFG/config.json"
  export DOCKER_CONFIG="$NEWCFG"; [ -n "$HOST" ] && { export DOCKER_HOST="$HOST"; printf '%s\n' "$HOST" > "$DIR/data/docker-host"; }  # ./palverse uses the same
  say "Docker's login helper (docker-credential-$STORE) is not installed: using a separate Docker config for Palverse."
  $DOCKER compose version >/dev/null 2>&1 || die "docker compose is missing with the separate config. Install the Docker Compose plugin, then run this again."
fi

# 3. Settings and secrets (made once, kept on every later run)
NAME=${NAME:-$( [ -f .env ] && sed -n 's/^PV_NAME=//p' .env || true )}; NAME=${NAME:-palverse}  # no .env yet: a new install
[[ "$NAME" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || die "--name: use lowercase letters, digits, - and _ (e.g. palverse2)."
dc() { $DOCKER compose -p "$NAME" -f docker-compose.prod.yml "$@"; }
if [ ! -f .env ]; then
  # an old database on this machine whose settings file is gone: its password is lost, so starting over it would fail
  if $DOCKER volume inspect "${NAME}_mongo" >/dev/null 2>&1; then
    die "This computer already has a Palverse database (Docker volume ${NAME}_mongo) from another install, but not its settings (.env).
       Either run ./install.sh in that install's folder, or start a separate one here:  ./install.sh --name palverse2 --port 8081
       or delete the old data for good:  docker volume rm ${NAME}_mongo ${NAME}_files"
  fi
  case "$DOMAIN" in localhost|localhost:*|127.0.0.1|127.0.0.1:*|0.0.0.0) DOMAIN="" ;; esac  # this computer: no certificate, plain http
  if [ -n "$DOMAIN" ]; then ORIGIN="https://$DOMAIN"; BIND=127.0.0.1; PROFILES=https
  elif [ $USE_IP = 1 ]; then
    IP=$( (hostname -I 2>/dev/null || ipconfig getifaddr en0 2>/dev/null || true) | awk '{print $1}')
    [ -n "$IP" ] || die "--ip: could not find this machine's IP address. Use --domain, or open http://localhost:$PORT here."
    ORIGIN="http://$IP:$PORT"; BIND=0.0.0.0; PROFILES=""
  else ORIGIN="http://localhost:$PORT"; BIND=127.0.0.1; PROFILES=""  # the default: this computer only
  fi
  umask 077
  cat > .env <<ENV
# Made by install.sh. Keep this file private: it holds the database password and the setup token.
PV_NAME=$NAME
PV_DOMAIN=$DOMAIN
PV_ORIGINS=$ORIGIN
PV_BIND=$BIND
PV_HTTP_PORT=$PORT
COMPOSE_PROFILES=$PROFILES
MONGO_ROOT_USER=palverse
MONGO_ROOT_PASSWORD=$(rand 40)
PV_SETUP_TOKEN=$(rand 24)
PV_AGENT_TOKEN=$(rand 48)
ENV
  say "Settings written to $DIR/.env"
fi
# an install from before the agent was in the bundle: give it the agent's token (the API and the agent share it)
grep -q '^PV_AGENT_TOKEN=.' .env || printf 'PV_AGENT_TOKEN=%s\n' "$(rand 48)" >> .env
# an earlier run that took "localhost" as a domain: make it a local install (http://localhost:PORT, no Caddy), passwords kept
if grep -qE '^PV_DOMAIN=(localhost|127\.0\.0\.1)' .env; then
  P=$(sed -n 's/^PV_HTTP_PORT=//p' .env || true); P=${P:-$PORT}
  sed -i.bak -e 's#^PV_DOMAIN=.*#PV_DOMAIN=#' -e "s#^PV_ORIGINS=.*#PV_ORIGINS=http://localhost:$P#" -e 's#^PV_BIND=.*#PV_BIND=127.0.0.1#' \
             -e 's#^COMPOSE_PROFILES=.*#COMPOSE_PROFILES=#' .env && rm -f .env.bak
  dc --profile https rm -sf caddy >/dev/null 2>&1 || true
  say "localhost is this computer: Palverse runs at http://localhost:$P (no HTTPS certificate needed)."
fi
mkdir -p data/secrets && chmod 700 data/secrets
[ -s data/secrets/password.txt ] || rand 48 > data/secrets/password.txt
[ -s data/secrets/ingest-token.txt ] || rand 40 > data/secrets/ingest-token.txt
[ -s data/secrets/bot-key-enc.key ] || head -c 32 /dev/urandom | base64 > data/secrets/bot-key-enc.key
chmod 600 data/secrets/*
# The images for this code: published per commit at ghcr.io (.github/workflows/images.yml). The tag is kept in .env, so that
# `palverse start` uses the same images. A checkout that is not a git clone, or has local changes, builds its own (tag local).
TAG=$(git rev-parse HEAD 2>/dev/null || echo local)
# the registry of the GitHub repository this was cloned from (a fork publishes its own): ghcr.io/<owner>; none: build here
OWNER=$(git remote get-url origin 2>/dev/null | sed -nE 's#^(https://|git@)github\.com[:/]([^/]+)/[^/]+$#\2#p' | tr '[:upper:]' '[:lower:]' || true)
IMAGES=${PV_IMAGES:-${OWNER:+ghcr.io/$OWNER}}; [ -n "$IMAGES" ] || { IMAGES=palverse; TAG=local; }
if [ "$TAG" != local ] && [ -n "$(git status --porcelain -- api-py sitebuilder skills 2>/dev/null)" ]; then TAG=local; BUILD=1; say "The code here was changed: building the images on this machine."; fi
for kv in "PV_IMAGES=$IMAGES" "PV_IMAGE_TAG=$TAG"; do
  if grep -q "^${kv%%=*}=" .env; then sed -i.bak "s#^${kv%%=*}=.*#$kv#" .env && rm -f .env.bak; else printf '%s\n' "$kv" >> .env; fi
done
set -a; . ./.env; set +a

# 4. Start
if [ -z "$(dc ps -q api 2>/dev/null)" ] && (curl -s -m 2 -o /dev/null "http://127.0.0.1:${PV_HTTP_PORT}/" 2>/dev/null || nc -z 127.0.0.1 "${PV_HTTP_PORT}" 2>/dev/null); then
  die "Port ${PV_HTTP_PORT} is already used by another program. Stop it, or use another port: ./install.sh --port 8081 (a new install), or change PV_HTTP_PORT in .env."
fi
if [ "$BUILD" != 1 ] && [ "$TAG" != local ] && { say "Downloading the Palverse images..."; dc pull -q api agent 2>/dev/null; }; then
  say "Starting Palverse..."; dc up -d
else
  [ "$BUILD" = 1 ] || say "No published images for this version yet: building them here instead."
  say "Starting Palverse (building the images on this machine: a few minutes)..."; dc up -d --build
fi
[ $UPDATE = 1 ] && dc restart api >/dev/null  # its pages (api/*.html) are read at start: an update brings new ones
say "Waiting for Palverse to answer..."
for i in $(seq 1 90); do
  curl -fsS "http://127.0.0.1:${PV_HTTP_PORT}/api/auth/config" >/dev/null 2>&1 && break
  state=$(dc ps -a --format '{{.State}}' api 2>/dev/null || true)
  if [ "$i" -gt 5 ] && [[ "$state" =~ exited|restarting|dead ]]; then
    dc logs --tail 25 api >&2 || true; die "The Palverse API stopped (above: why). Fix it, then run ./install.sh again."
  fi
  [ "$i" = 90 ] && { dc logs --tail 25 api >&2 || true; die "Palverse did not answer in 6 minutes (above: the API log)."; }
  sleep 4
done

# 5. The palverse command (start | stop | status | logs | update | enable | uninstall) in your PATH, and on Linux a service
chmod +x palverse
LINK=""; SYS=/usr/local/bin; NOTE=""
if [ "$(readlink "$SYS/$NAME" 2>/dev/null || true)" = "$DIR/palverse" ]; then LINK="$SYS/$NAME"  # linked on an earlier run
elif [ -d "$SYS" ] && [ -w "$SYS" ]; then ln -sf "$DIR/palverse" "$SYS/$NAME" && LINK="$SYS/$NAME"
elif [ -n "$SUDO" ]; then $SUDO mkdir -p "$SYS" && $SUDO ln -sf "$DIR/palverse" "$SYS/$NAME" && LINK="$SYS/$NAME" || true  # Linux
elif [ "$(uname -s)" = Darwin ] && [ $YES = 0 ] && ( : </dev/tty >/dev/tty ) 2>/dev/null; then  # a terminal to ask in (not CI, not a script)
  # a Mac whose /usr/local/bin belongs to the system (Apple silicon): ask once; no keeps it in ~/.local/bin
  ANS=""; printf 'Add the %s command to %s? It needs your Mac password. [Y/n] ' "$NAME" "$SYS" >/dev/tty; read -r ANS </dev/tty || true
  if [[ ! "$ANS" =~ ^[Nn] ]] && sudo mkdir -p "$SYS" </dev/tty && sudo ln -sf "$DIR/palverse" "$SYS/$NAME" </dev/tty; then LINK="$SYS/$NAME"; fi
fi
if [ -z "$LINK" ]; then  # ~/.local/bin, and that folder in your PATH from the next terminal on
  mkdir -p "$HOME/.local/bin" && ln -sf "$DIR/palverse" "$HOME/.local/bin/$NAME" && LINK="$HOME/.local/bin/$NAME"
  case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *)
    case "${SHELL:-}" in */zsh) RC="$HOME/.zshrc" ;; */bash) [ "$(uname -s)" = Darwin ] && RC="$HOME/.bash_profile" || RC="$HOME/.bashrc" ;; *) RC="$HOME/.profile" ;; esac
    if ! grep -qs '\.local/bin' "$RC"; then
      printf '\nexport PATH="$HOME/.local/bin:$PATH"  # added by the Palverse installer (the %s command)\n' "$NAME" >> "$RC"
    fi
    NOTE="Open a new terminal to use the $NAME command (~/.local/bin was added to your PATH in $RC)." ;;
  esac
fi
CMD=$NAME; command -v "$NAME" >/dev/null 2>&1 || CMD="$DIR/palverse"  # not in this shell's PATH yet: the full path
if [ "$(uname -s)" = Linux ] && [ ! -f data/autostart-off ] && command -v systemctl >/dev/null && [ -d /run/systemd/system ]; then ./palverse enable || true; fi
if [ "$(uname -s)" = Darwin ] && [ ! -f data/autostart-off ]; then ./palverse enable >/dev/null || true; fi  # a login item, so a reboot brings it back (unless "palverse disable" turned it off)

# 6. What next
NEEDED=$(curl -fsS "http://127.0.0.1:${PV_HTTP_PORT}/api/setup" 2>/dev/null | grep -o '"needed": *true' || true)
echo
echo "  ┌──────────────────────────────────────────────────────────────────────"
echo "  │  Palverse is running: $PV_ORIGINS"
if [ -n "$NEEDED" ]; then
  echo "  │"
  echo "  │  1. Open  $PV_ORIGINS/setup"
  echo "  │  2. Enter this setup token:  $PV_SETUP_TOKEN"
  echo "  │  3. Choose your email and password. You are the owner."
  echo "  │  4. Follow 'Getting started' in the app: connect an AI (one API key), say hello to your team."
fi
[ -n "${PV_DOMAIN:-}" ] && echo "  │  HTTPS: the certificate is made on the first visit (DNS for $PV_DOMAIN must point here)."
echo "  │"
echo "  │  $CMD start | stop | restart | status | logs | update | uninstall"
[ -n "$NOTE" ] && echo "  │  $NOTE"
if [ "$(uname -s)" = Linux ] && [ -f "/etc/systemd/system/$NAME.service" ]; then
  echo "  │  It is a service too, started at boot:  sudo systemctl start|stop|status $NAME"
elif [ "$(uname -s)" = Darwin ] && [ -f "$HOME/Library/LaunchAgents/io.palverse.$NAME.plist" ]; then
  echo "  │  It starts when you log in (Docker too). Turn that off:  $CMD disable"
else echo "  │  Start it at login/boot:  $CMD enable"; fi
echo "  └──────────────────────────────────────────────────────────────────────"
