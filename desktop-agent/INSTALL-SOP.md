# Palverse Agent Installation SOP

Use this procedure to install, pair, and verify Palverse Agent on Windows or macOS, or as a headless service on a Linux VPS.

| Target | Prerequisites | What runs |
|---|---|---|
| Windows x64 or ARM64 | The Windows executable for the PC's architecture | Notification-area app with interactive approval |
| macOS 13 or later | The universal Mac ZIP (it carries its own Python), or Xcode Command Line Tools to build it | Menu-bar app with interactive approval |
| Linux VPS | systemd, Python 3.9+ (`/usr/bin/python3`, `/usr/local/bin/python3` or `python3.9`–`3.14`; or set `PALVERSE_PYTHON`), sudo access, and a checkout of this repository | Command and file service with journald logs |

Each device needs outbound HTTPS access to Palverse. Use a workspace owner or admin account to pair and test.

## Pairing

In Palverse, open **Agent Settings → Capabilities → Computers → Add a computer** for the agent that should use the device. Generate a fresh code for each device when you are ready to pair it. A code can be used once and expires after 15 minutes.

Pairing authorizes the agent you selected. You can review access, pause a device, or remove it from **Computers**.

## Windows

1. Choose `Palverse-Agent-win-x64.exe` for an x64 PC or `Palverse-Agent-win-arm64.exe` for an ARM64 PC. Use the executable from your trusted build or release source. Current Windows builds are unsigned.
2. Put the executable in a permanent folder and open it. It includes Python, .NET, and the agent core and prepares a private runtime on first launch.
3. Enter the pairing code and an optional name. Open **Settings** from the notification area and confirm the device is **Online**. Leave **Ask before acting** selected for the smoke test.
4. If the app should start when you sign in, enable **Open Palverse Agent at login** in Settings.

### Windows from PowerShell (no app)

In **Computers → Add a computer**, select **Windows PowerShell** and run the copied commands in PowerShell as the person who uses
the PC. No administrator is needed. By default the agent runs in that window and asks there before each action. **Run in the
background, without asking** sets `mode auto` and starts it hidden at each sign-in: choose it only where agents may run commands
unattended. Check it with `palverse-agent status` and `palverse-agent logs`; upgrade with `palverse-agent update`; remove it with
`palverse-agent uninstall`, then delete the computer in Palverse. When agents also need screenshots, install the app as well: both
can run at once, each paired with its own code.

### Build the Windows app

To build the executable from source, run the command for your architecture from the repository root in PowerShell with the .NET 8 SDK installed:

```powershell
.\desktop-agent\windows\build_app.ps1 -Runtime win-x64
.\desktop-agent\windows\build_app.ps1 -Runtime win-arm64
```

The executables are written to `desktop-agent/dist/`. The build downloads and verifies the matching embedded Python runtime.

## macOS

**Install from ZIP.** Extract `Palverse-Agent-mac.zip` and move **Palverse Agent.app** to **Applications**. If you are replacing a copy, quit the app from the menu bar and keep a backup of the old bundle before moving in the new one.

**Build and install from source.** With Xcode Command Line Tools and Python installed, quit the running app and run this from the repository root:

```sh
./desktop-agent/mac/rebuild_and_test.sh --install
```

The script runs tests, verifies the signed universal bundle and ZIP, backs up the app in `/Applications` if present, and opens the installed copy.

Open **Palverse Agent → Settings** in the menu bar. Enter the pairing code if prompted and confirm **Online**. Leave **Ask me** selected. Only if desktop control is needed, turn on **Settings → Remote Control → Enable Remote Control**. For keyboard and mouse actions, grant **Accessibility**. For screenshots, grant **Screen Recording**. Use **Ask macOS** in Settings to open the relevant permission pane, then quit and reopen the app after granting permission. Local ad hoc builds can require permission again after a rebuild. Enable **Open Palverse Agent at login** if desired.

## Linux VPS

In **Computers → Add a computer**, select **Linux VPS service** and copy the setup commands to the VPS terminal.
The commands download the service package from Palverse, pair under the service account, and start the unit.
The Computers panel updates while it is open and shows **Online** after the first heartbeat.

To install from a repository checkout instead, run the following from its root. Replace `CODE` with a fresh pairing code.

```sh
sudo ./desktop-agent/linux/install_service.sh
sudo -H -u palverse-agent /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py pair CODE --name "Linux VPS"
sudo -H -u palverse-agent /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py mode auto
sudo systemctl enable --now palverse-desktop-agent.service
sudo systemctl status --no-pager palverse-desktop-agent.service
```

Confirm the service is **active (running)** and the device is **Online** in Palverse. The service runs as the dedicated `palverse-agent` user and starts commands in `/var/lib/palverse-agent/Palverse` by default. It has no settings UI. Setting `mode auto` authorizes the paired agent to execute commands and file jobs without a local approval prompt.

### Update an existing Linux systemd agent to 0.9.8

Use SSH or the server console. Wait for running jobs to finish. Restarting the service ends existing terminal sessions.
This procedure keeps the service account, systemd overrides, pairing and workspace. It applies to the standard
`/opt/palverse-agent` installation with Python 3.9 or later. Remote Chrome uses a different service.

```bash
(
  set -eu
  cd /opt/palverse-agent
  sudo systemctl is-active palverse-desktop-agent
  sudo systemctl show palverse-desktop-agent -p User -p ExecStart
  tmp=$(mktemp -d)
  trap 'rm -f "$tmp/palverse_agent.py"; rmdir "$tmp"' EXIT
  curl -fsSL 'https://palverse.io/download/palverse_agent.py?v=0.9.8' -o "$tmp/palverse_agent.py"
  echo "cbfdb573b1ab95304f131e161c89f0916d791404faf76bf9bcaf9faecf827533  $tmp/palverse_agent.py" | sha256sum -c -
  ./python -c 'import sys; assert sys.version_info >= (3,9)'
  sudo cp -p palverse_agent.py palverse_agent.py.previous
  sudo install -m 0644 "$tmp/palverse_agent.py" palverse_agent.py.new
  sudo mv palverse_agent.py.new palverse_agent.py
  sudo systemctl restart palverse-desktop-agent
  sleep 3
  sudo systemctl is-active palverse-desktop-agent
)
```

If the checksum fails, stop. The download may have advanced beyond this release.
Refresh Computers and confirm Online and v0.9.8. Open a new CLI. Submit `cd /tmp`, then `pwd`, then
`export PV_SESSION_TEST=ok`, then `echo "$PV_SESSION_TEST"` separately. Expect `/tmp` and `ok`.

If the upgraded service fails, inspect `sudo journalctl -u palverse-desktop-agent -n 40 --no-pager`.
To restore the previous installation after a successful backup, run these commands over SSH.

```bash
sudo cp -p /opt/palverse-agent/palverse_agent.py.previous /opt/palverse-agent/palverse_agent.py &&
sudo systemctl restart palverse-desktop-agent
```

### Run as root (administrators only)

The setup in Palverse has a **Run the service as root** checkbox. Turn it on only if you administer the VPS: the agent then runs every command as root without the service sandbox, so a wrong command can delete data or break the system. From a checkout, the same install is:

```sh
sudo ./desktop-agent/linux/install_service.sh agent --root
sudo env HOME=/var/lib/palverse-agent /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py pair CODE --name "Linux VPS"
sudo env HOME=/var/lib/palverse-agent /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py mode auto
sudo systemctl enable palverse-desktop-agent.service
sudo systemctl restart palverse-desktop-agent.service
```

`--root` writes `/etc/systemd/system/palverse-desktop-agent.service.d/palverse-root.conf`. Rerunning the installer without `--root` removes it and hands `/var/lib/palverse-agent` back to `palverse-agent`; restart the unit afterwards. Palverse shows **runs as root** on such a computer (agent 0.8.3 or later).

Inspect logs or stop the service with:

```sh
sudo journalctl -u palverse-desktop-agent.service -n 50 --no-pager
sudo systemctl stop palverse-desktop-agent.service
```

### Optional Linux Remote Chrome service

(Not the Selenium Grid: to let agents use the Grid's real Chrome, see [docs/remote-chrome-sop.md](../docs/remote-chrome-sop.md).)

Install Chrome or Chromium and the Python venv package on the VPS. Chrome must be able to start with its Linux sandbox enabled. The Palverse API and Computers skill must include Remote Chrome support before agents can submit captures.

Use a separate pairing code for the browser service:

```sh
sudo ./desktop-agent/linux/install_service.sh remote-chrome
sudo -H -u palverse-chrome /opt/palverse-remote-chrome/venv/bin/python /opt/palverse-remote-chrome/palverse_agent.py pair CODE --name "Remote Chrome"
sudo -H -u palverse-chrome /opt/palverse-remote-chrome/venv/bin/python /opt/palverse-remote-chrome/palverse_agent.py mode auto
sudo systemctl enable --now palverse-remote-chrome.service
sudo systemctl status --no-pager palverse-remote-chrome.service
```

Verify the device shows as **Remote Chrome** and **Online**. Ask the paired agent to capture the title, page text, and a screenshot of `https://www.iana.org/domains/reserved` using that device. Inspect failures with `sudo journalctl -u palverse-remote-chrome.service -n 50 --no-pager`.

## When a computer cannot connect

Palverse Agent checks its own connection (agent 0.8.7 or later). When it cannot reach Palverse, or pairing fails, Settings shows a **Connection** section that names each problem and how to fix it:

| Problem | What the person does |
|---|---|
| Firewall or security software on the PC blocks the agent | Windows: **Fix it** (one administrator prompt) allows the app and its Python in Windows Firewall (outgoing 443) and Defender |
| The network needs a proxy, or the proxy needs a sign-in | Enter it under Connection as `http://host:port` or `http://user:password@host:port`. On Windows the app already uses the proxy Windows uses, including PAC and WPAD |
| DNS, firewall, web filter or HTTPS inspection on the network | **Copy message for IT**: it asks to allow outgoing HTTPS to palverse.io and agent.palverse.io without inspection |
| Wrong clock, no internet, computer removed in Palverse | The fix is shown in the section |

**Check again** reruns the checks; **Check connection** (Windows) runs them at any time. On a Linux service, run `sudo /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py doctor`; the service journal also logs the problem when the agent goes offline.

If the Windows app stays on **Starting…**, its core is not answering. From agent 0.8.8 the app writes the core's errors to `%LOCALAPPDATA%\Palverse Agent\agent.log` and shows the last one in Settings. For any version, run [windows/report-agent.ps1](windows/report-agent.ps1) on the PC (no administrator needed): it starts the core the way the app does, records its errors, the settings with secrets masked, the connection and Defender detections, and saves `palverse-agent-report.txt` on the Desktop.

For IT teams, [windows/allow-network.ps1](windows/allow-network.ps1) applies the same Windows fixes from an Administrator PowerShell and checks the network first (`-CheckOnly` reports only).

## Acceptance checks

1. In an authorized Palverse chat, ask the agent to run `echo palverse-agent-ok` on the named device. Confirm the output contains `palverse-agent-ok`. On Windows and macOS, choose **Allow once** when prompted.
2. On Windows and macOS, repeat the job and choose **Deny**. Confirm Palverse reports the denial. Then test a screenshot and typing into a blank Notepad or TextEdit document. Keep Windows unlocked and use a regular application running at the same privilege level as Palverse Agent.
3. On Linux, confirm the command appears in the service journal and that the service runs under the `palverse-agent` account. For optional browser testing, use the separate Remote Chrome device and acceptance check above.

If a device shows **Offline**, check that the desktop app is running or the systemd unit is active, that the host can reach Palverse, and that the intended agent still has access in **Computers**.

## Upgrade or retire

- **Windows and macOS** — Quit the app before replacing it with the new package. Reopen it and repeat the command smoke test. Quit the app and remove the device in Palverse when retiring it. Disable the app's start-at-login setting if enabled.
- **Linux** — Rerun the installer with the same service argument, then restart the matching unit with `sudo systemctl restart palverse-desktop-agent.service` or `sudo systemctl restart palverse-remote-chrome.service`. To uninstall, press **Uninstall…** on the computer in Palverse and run the commands it shows: they stop and disable the unit, remove the unit file and any root drop-in, `/opt/<folder>`, `/var/lib/<folder>` (with the agent's files there) and the service account. Then remove the device in Palverse.

For build details and service configuration, see the [Palverse desktop agent README](README.md).
