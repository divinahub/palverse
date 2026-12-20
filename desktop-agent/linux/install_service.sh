#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this installer with sudo." >&2
    exit 1
fi

if [ "$(uname -s)" != Linux ] || [ ! -d /run/systemd/system ]; then
    echo "This installer requires Linux running systemd." >&2
    exit 1
fi

# Python 3.9+: PALVERSE_PYTHON if given, else the first system copy new enough (an old /usr/bin/python3 is common on
# Ubuntu 18.04 / CentOS 7). The service and the pairing commands use it through the link /opt/<folder>/python.
python=
for c in ${PALVERSE_PYTHON:-} /usr/bin/python3 /usr/local/bin/python3 \
         /usr/bin/python3.14 /usr/bin/python3.13 /usr/bin/python3.12 /usr/bin/python3.11 /usr/bin/python3.10 /usr/bin/python3.9 \
         /usr/local/bin/python3.14 /usr/local/bin/python3.13 /usr/local/bin/python3.12 /usr/local/bin/python3.11 /usr/local/bin/python3.10 /usr/local/bin/python3.9; do
    if [ -x "$c" ] && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then python=$c; break; fi
done
if [ -z "$python" ]; then
    echo "Palverse Agent needs Python 3.9 or later; /usr/bin/python3 is $(/usr/bin/python3 -V 2>&1 || echo missing)." >&2
    echo "Install one, then run the setup again, for example:" >&2
    echo "  Ubuntu/Debian: sudo apt install python3.9   (Ubuntu 18.04: add the deadsnakes PPA first)" >&2
    echo "  RHEL/CentOS/Alma/Rocky: sudo dnf install python39   (CentOS 7: sudo yum install python3 is 3.6, too old)" >&2
    echo "Or point at one: sudo PALVERSE_PYTHON=/path/to/python3 sh install_service.sh ..." >&2
    exit 1
fi

src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
as_root=no
if [ "${2:-}" = --root ]; then as_root=yes; elif [ -n "${2:-}" ]; then echo "Usage: $0 [agent [--root]|remote-chrome]" >&2; exit 2; fi
case ${1:-agent} in
    agent) account=palverse-agent; service=palverse-desktop-agent; folder=palverse-agent ;;
    remote-chrome) account=palverse-chrome; service=palverse-remote-chrome; folder=palverse-remote-chrome ;;
    *) echo "Usage: $0 [agent [--root]|remote-chrome]" >&2; exit 2 ;;
esac
if [ "$as_root" = yes ] && [ "$service" != palverse-desktop-agent ]; then
    echo "Only the agent service can run as root." >&2
    exit 2
fi
state=/var/lib/$folder
target=/opt/$folder

if [ "$service" = palverse-remote-chrome ]; then
    "$python" -c 'import venv'
fi
if ! getent passwd "$account" >/dev/null; then
    useradd --system --user-group --no-create-home --home-dir "$state" --shell /bin/false "$account"
fi

if [ "$(id -u "$account")" -eq 0 ] ||
   [ "$(id -gn "$account")" != "$account" ] ||
   [ "$(getent passwd "$account" | cut -d: -f6)" != "$state" ]; then
    echo "The existing $account account must be non-root with home $state and primary group $account." >&2
    exit 1
fi

install -d -o "$account" -g "$account" -m 0700 "$state"
install -d -o root -g root -m 0755 "$target"
install -o root -g root -m 0644 "$src/../palverse_agent.py" "$target/palverse_agent.py"
ln -sfn "$python" "$target/python"
if [ "$service" = palverse-remote-chrome ]; then
    install -o root -g root -m 0644 "$src/remote_chrome.py" "$target/remote_chrome.py"
    "$python" -m venv "$target/venv"
    "$target/venv/bin/python" -m pip install -r "$src/chrome-requirements.txt"
fi
install -o root -g root -m 0644 "$src/$service.service" "/etc/systemd/system/$service.service"
dropin=/etc/systemd/system/$service.service.d/palverse-root.conf
if [ "$as_root" = yes ]; then
    # Full access: the agent's commands run as root with no systemd sandbox.
    install -d -o root -g root -m 0755 "$(dirname "$dropin")"
    cat > "$dropin" <<'UNIT'
[Service]
User=root
Group=root
NoNewPrivileges=no
PrivateTmp=no
PrivateDevices=no
ProtectHome=no
ProtectSystem=no
UNIT
    chmod 0644 "$dropin"
    chown -R root:root "$state"
    owner=root
else
    rm -f "$dropin"
    rmdir "$(dirname "$dropin")" 2>/dev/null || true
    chown -R "$account:$account" "$state"
    owner=$account
fi
systemctl daemon-reload
echo "Installed $service.service to run as $owner with $("$python" -V 2>&1) ($python). Pair the $owner account before starting it."
