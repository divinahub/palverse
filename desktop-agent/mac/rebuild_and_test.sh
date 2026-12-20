#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'HELP'
Usage: rebuild_and_test.sh [--install]

Run the agent and settings tests, rebuild the universal Mac app and ZIP,
and verify the bundle signature and bundled Python core.

  --install   Back up the current app in /Applications, install the
              verified build there, and open it for a manual smoke test.
HELP
}

install_app=false
case ${1:-} in
    '') ;;
    --install) install_app=true ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac
if (( $# > 1 )); then usage >&2; exit 2; fi

if [[ $(uname -s) != Darwin ]] || ! xcode-select -p >/dev/null 2>&1; then
    echo "Build on macOS with Xcode Command Line Tools installed." >&2
    exit 1
fi
if ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
    echo "Install Python 3.9 or later before building." >&2
    exit 1
fi
cd "$(dirname "$0")/.."
app="$PWD/dist/Palverse Agent.app"
binary="$app/Contents/MacOS/Palverse Agent"
core="$app/Contents/Resources/palverse_agent.py"
destination='/Applications/Palverse Agent.app'

for pid in $(pgrep -u "$(id -u)" -x 'Palverse Agent' || true); do
    running_binary=$(ps -p "$pid" -o comm= || true)
    if "$install_app" || [[ "$running_binary" == "$binary" ]]; then
        echo "Quit Palverse Agent from its menu-bar icon, then rerun this script." >&2
        exit 1
    fi
done

python3 test_agent.py
python3 test_ui.py
./mac/build_app.sh

codesign --verify --deep --strict "$app"
architectures=$(lipo -archs "$binary")
if [[ " $architectures " != *' arm64 '* || " $architectures " != *' x86_64 '* ]]; then
    echo "Expected arm64 and x86_64, got: $architectures" >&2
    exit 1
fi
cmp palverse_agent.py "$core"
for cpu in arm64 x86_64; do  # the bundled Python of each CPU (x86_64 runs under Rosetta on Apple silicon, when installed)
    py="$app/Contents/Resources/python/$cpu/bin/python3"
    [[ -x "$py" ]] || { echo "Missing bundled Python for $cpu" >&2; exit 1; }
    if [[ $cpu == "$(uname -m)" ]]; then
        "$py" -I -c 'import ctypes, ssl, sqlite3, json, urllib.request' || { echo "Bundled Python ($cpu) lacks a module" >&2; exit 1; }
    fi
done
version=$("$app/Contents/Resources/python/$(uname -m)/bin/python3" -I "$core" version)
bundle_version=$(/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' "$app/Contents/Info.plist")
if [[ "$version" != "$bundle_version" ]]; then
    echo "The bundle version and Python core version differ." >&2
    exit 1
fi
unzip -tq dist/Palverse-Agent-mac.zip

echo "Verified Palverse Agent $version for arm64 and x86_64."
echo "ZIP: $PWD/dist/Palverse-Agent-mac.zip"

if "$install_app"; then
    # Stage the copy before moving the installed app, on the same filesystem.
    if ! stage=$(mktemp -d /Applications/.palverse-agent.XXXXXX); then
        echo "Cannot write to /Applications. The verified build is available at $app." >&2
        exit 1
    fi
    trap 'rm -rf -- "$stage"' EXIT
    staged="$stage/Palverse Agent.app"
    ditto "$app" "$staged"
    codesign --verify --deep --strict "$staged"
    backup=''
    if [[ -e "$destination" || -L "$destination" ]]; then
        backup="/Applications/Palverse Agent backup ${stage##*.}.app"
        mv -n "$destination" "$backup"
        if [[ -e "$destination" || -L "$destination" ]]; then
            echo "Could not back up the installed app to $backup." >&2
            exit 1
        fi
        echo "Previous app saved to $backup"
    fi
    if ! mv -n "$staged" "$destination" || [[ -e "$staged" ]]; then
        if [[ -n "$backup" ]] && [[ ! -e "$destination" && ! -L "$destination" ]]; then
            mv -n "$backup" "$destination"
        fi
        echo "Could not install the new app at $destination." >&2
        exit 1
    fi
    open "$destination"
else
    echo "App: $app"
fi

cat <<'CHECKLIST'

Manual smoke test
1. Open the menu-bar app's Settings and check the version and Online status.
2. Ask your paired Palverse agent to run printf 'palverse-mac-ok\n'.
   Choose Allow once. Repeat and choose Deny.
3. Open a blank TextEdit document and test a screenshot and typing.
   Check Accessibility and Screen Recording in Settings if prompted.
4. Pause, confirm that new jobs stop, then resume and retry the command.
CHECKLIST
