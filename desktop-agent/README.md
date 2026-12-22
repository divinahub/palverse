# Palverse desktop agent

Lets a workspace's Palverse AI agents use the person's own computer, with their permission: run a command, list, read and write
files in chosen folders, take a screenshot. A separate program (no Palverse code inside), meant to be given to tenants to install.
Native apps are available for macOS and Windows. The shared core also runs from a terminal. Protocol: [PROTOCOL.md](PROTOCOL.md).

**Mac users:** follow [Install Palverse Agent on your Mac](INSTALL-MAC.md), step by step (the app, or Terminal with start at login,
and how agents ask for passwords). See the [installation SOP](INSTALL-SOP.md) for pairing and verification on Windows, macOS, and Linux.

## Chat on macOS

Open **Chat** from the menu bar and sign in with your workspace owner or admin email and password.
Check the server address before signing in. For self-hosting, enter the HTTPS origin or a localhost URL.
Chats restores your workspace after a restart using a session token in macOS Keychain. Your password is never saved.
Sign out from the workspace menu to remove the token and revoke it on the server. A password reset revokes all desktop sessions.
Older servers only issue a seven-day cookie. Update the server and sign in again to enable persistent sessions.

Select an agent and send a message. Try `/help`, `/status` or `/automations`. **Stop** interrupts a running turn.
`/new` clears this conversation, including its history in the web app under Agents → Chat. Telegram has separate history.
Use **Settings** (⌘,) for pairing, permissions, local brains and recent actions. Chat works without pairing. Remote Control is off by default. Enable it under **Settings → Remote Control** to request Accessibility and Screen Recording permissions. The same tab includes **Local Tools** for Remote Chrome and local brains. These work independently of the Remote Control switch.

### Switch brains from Chats

Click the brain or model name in the chat header to open **Brain Pool**. Choose a working brain for the selected agent.
A switch starts fresh model sessions across that agent’s channels. The chat transcript stays visible.
Stop active turns before switching. Auto-rotation and the pool order apply to the entire workspace.

Add a Codex or Claude Code brain and complete provider sign-in. Use the menu beside a brain to verify, reconnect,
rename, reorder or remove it. Disconnect assigned agents before deletion. Shared brains are managed in the originating
workspace. For local brains, use **Settings → Remote Control** on the paired computer.

## One worker per computer and server

When another worker is connected to the same Palverse server, the second app warns you.
**Keep Existing** leaves that worker running. **Stop and Take Over** interrupts its work and starts
the new worker after the old one releases its lock. This does not unpair the computer or uninstall
a login service. A configured service can resume when the app quits.

For a terminal session, confirm the prompt or run `python3 palverse_agent.py run --take-over`.
Unattended starts never replace a worker without an explicit request. If the other worker belongs to
another OS account or is an older version the app cannot verify, stop it from its original account.
The lock uses the server URL, ignoring hostname case, default ports and trailing slashes. Different
servers can run in separate configuration folders. Upgrade all installations for cross-profile detection.

## Use

1. Palverse → Agent Settings (the agent that should use the computer) → Capabilities → 💻 Computers → **Add a computer**: a code.
2. On the computer (Python 3.9+, nothing to install):
   ```
   curl -O https://palverse.io/download/palverse_agent.py
   python3 palverse_agent.py pair CODE
   python3 palverse_agent.py
   ```
3. Ask the agent in its chat, e.g. "what is in my Palverse folder on my Mac?". A macOS dialog asks you first (Allow / Deny).

**Settings page** (0.3): `python3 palverse_agent.py` also serves http://127.0.0.1:47860 (this computer only, a secret token in
the link); `python3 palverse_agent.py ui` opens it. There: pair with a code, Online / Pause, ask or auto, how long "Allow N min"
lasts, folders (macOS folder picker), macOS permissions (Accessibility, Screen Recording, with a button to System Settings), the
recent actions, Unpair, and **Run as a service**: a LaunchAgent (`~/Library/LaunchAgents/io.palverse.agent.plist`, log
`~/Library/Logs/Palverse Agent.log`) that starts it at login and keeps it running without a Terminal window. As a service the
macOS permissions belong to `python3`, not Terminal. Only one copy runs at a time.

From a terminal: `python3 palverse_agent.py service on` installs the same login service (`service off` removes it, `service status`
shows it); pair first, and keep `palverse_agent.py` where it is.

Without the service, keep the window open while agents may use the computer; Ctrl+C stops it (agents then see it as offline). `mode auto` lets allowed
agents act without the dialog; `folders add ~/Documents/Reports` widens what they may read and write (default `~/Palverse`).
Remove the computer in Palverse to revoke it at once.

## Palverse Agent.app (macOS, native)

One core, a native app per OS: `palverse_agent.py` does the work (pairing, jobs, dialogs, the local API on 127.0.0.1:47860); each
OS gets its own native UI that runs the core as its child and talks to that API (`/api/state`, `/api/action`, token `ui_token` in
the config). macOS: `mac/PalverseAgent.swift` (SwiftUI, macOS 13+), a menu-bar icon (status, Pause/Resume, Settings…, Quit) and a
Settings window (pair, ask mode, session length, folders with the native folder picker, macOS permissions with "Ask macOS",
Open at login through macOS login items, recent actions, unpair). The Windows app uses the same core and API.

`desktop-agent/mac/build_app.sh` builds `dist/Palverse Agent.app` (universal) and a zip. Because the core is the app's child,
macOS lists **Palverse Agent** in Privacy & Security instead of Terminal or Python. The app carries its own Python 3.14 (python-build-standalone, both CPUs), so users install nothing else; building
needs Xcode's command line tools. With a Developer ID Application certificate in the keychain and `NOTARY_PROFILE` set to a saved
`notarytool` profile, the build signs, notarizes and staples the app and also makes a notarized `Palverse-Agent-mac.dmg`; without
them it is signed for this Mac only. (`mac/launcher.c` is the older launcher without a native UI.)

**Releasing the Mac app:** publish the DMG as a GitHub release named `desktop-agent-v<VERSION>`, with the asset named exactly
`Palverse-Agent-mac.dmg`: `gh release create desktop-agent-v0.9.12 desktop-agent/dist/Palverse-Agent-mac.dmg --title "Palverse Agent 0.9.12 for Mac"`.
[INSTALL-MAC.md](INSTALL-MAC.md) links to `releases/latest/download/Palverse-Agent-mac.dmg`, so the Mac release must stay the
repository's latest: publish any other release with `--latest=false`.

From the repository root, run `./desktop-agent/mac/rebuild_and_test.sh` to run the local tests, rebuild the app,
and verify the app and ZIP. Add `--install` to back up the current copy in `/Applications`, install the verified build,
and open it. Quit the menu-bar app before installing or rebuilding the running copy. It prints the manual checks for pairing, approvals,
screenshots, input, and pause/resume.

## Palverse Agent.exe (Windows, native)

1. Get `Palverse-Agent-win-x64.exe` or `Palverse-Agent-win-arm64.exe` for your PC. Put it in a permanent folder and open it.
   The executable includes .NET, Python, and the agent core. It prepares its private runtime on first launch.
2. In Palverse, open Agent Settings → Capabilities → Computers → **Add a computer**. Enter the code in the Windows app.
3. Open settings from the notification area. You can pause or resume, choose whether actions ask for approval, manage folders,
   view recent actions, and enable **Open Palverse Agent at login** for your Windows account.

The approval dialog defaults to Deny and expires after two minutes. In Ask mode you can allow one action or grant a temporary
session. **Ask again** ends sessions. Moving the pointer to the top-left corner of the primary display cancels session approval
before the next action. Screenshots and pointer coordinates use the primary display's physical pixels. Desktop actions require
an unlocked Windows session and ordinary applications running at the same privilege level as the agent; when either is
missing, the action fails with a message saying which (0.9.2), instead of clicking or typing into nothing.

Mouse and keyboard work as on the Mac (0.9.2): Mac shortcuts do the same thing (`cmd` = Ctrl, so `cmd+c`, `cmd+l`,
`cmd+shift+t` work; `win` is the Windows key), punctuation keys work in shortcuts (`ctrl+/`, `ctrl+=`), typed line breaks and
tabs press Enter and Tab, drags send real mouse movement with the button held, scrolling is limited to 50 lines, and `open`
finds an app by its Start menu name (`Google Chrome`, `Zalo`, `Microsoft Excel`, Store apps such as `Calculator`).

While an agent works, Windows shows the same overlay as the Mac app (0.8.2+, `windows/ControlOverlay.cs`): a navy-and-blue
frame around the window it works in (the whole primary display for screen inspection and screenshots), a "Palverse is working
here" bar with a **Stop** button hanging from the frame's top edge, and the agent's own large arrow cursor, navy with a blue glow
while it acts and black between actions, which follows its drags. The agent's clicks pass through; the person's click on Stop
stops the agents. None of it shows in screenshots. It disappears 12 seconds after the last action, or at once on Stop or
Pause. `"Palverse Agent.exe" --overlay-demo` plays it over the front window for 16 seconds, without an agent.

From PowerShell with the .NET 8 SDK and Python 3 on PATH, build the self-contained Windows executable:

```powershell
.\desktop-agent\windows\build_app.ps1
.\desktop-agent\windows\build_app.ps1 -Runtime win-arm64
```

Builds are written to `desktop-agent/dist/Palverse-Agent-win-x64.exe` and
`desktop-agent/dist/Palverse-Agent-win-arm64.exe`. The build downloads and verifies the matching Python runtime.
Windows builds are unsigned. Each build also writes `<exe>.version`, which the deploy uses for the update manifest.

The Windows app updates itself (0.8.0+; **Update automatically** in its settings, on by default). A minute after start and
every 6 hours it reads `https://palverse.io/download/agent-latest.json`, which the deploy script writes from the builds it
uploads. When that names a newer version and no action or "Allow N min" session is running, it downloads the new exe next
to itself, checks its SHA-256 and size, renames itself to `<exe>.old`, puts the new file in its place (the login entry keeps
working), starts it with `--updated`, and quits. The new copy waits for the old one, removes `<exe>.old` and older runtimes,
and shows "Updated to version …". **Check for updates** in the settings checks at once.

## Desktop video (Windows 0.9.7+)

The first approved image establishes the physical display dimensions. The viewer then offers one receive-only WebRTC
video track. The native desktop app requires automatic access or an active timed approval for the same viewer.
A one-time approval covers only a snapshot. The agent checks the Windows desktop and local Stop state on every
frame and checks the paired device lease with Palverse every second. The browser renews that lease every two seconds.
The WebRTC connection carries no keyboard events, audio, clipboard or files. Input continues through the
workspace owner's authenticated API, even when video resolution changes.

Direct video requires a working ICE path between the two machines. No third party is configured by default.
To enable NAT discovery, set PV_DESKTOP_STUN on the API to a trusted endpoint such as stun:stun.example.org:3478.
That endpoint sees the peers' network addresses. There is no TURN relay. When direct video cannot connect,
the viewer uses HTTPS snapshots and labels them Snapshot. The Windows agent also supports in-process JPEG capture.
The sender targets 10-20 frames per second, adapting to loss, round trip time and encoding load. Actual speed varies.

The Windows packager verifies the SHA-256 hashes in windows/rtc-wheels.lock and adds the wheels to the embedded
Python archive. Keep the license files with the runtime. For a local integration test, set RTC_PYTHON to the
interpreter in an extracted agent runtime and run node frontend/desktop-view.ui.mjs from the repository root.
The fixture sends synthetic pixels only. Set RTC_FALLBACK=1 to test a failed negotiation.

## Windows VPS without an open RDP client (desktop app 0.9.6+)

Use only on a dedicated machine with a private provider console. **The console stays signed in and unlocked.**
Anyone with console access can operate that Windows account. Keep Windows authentication and lock policies in place.

**Enable Unattended VPS** defaults to on for Windows Server and off for desktop Windows. Each Windows user can override it.
The setting makes the handoff available in Settings and the tray menu. It does not grant automatic access or disconnect RDP by itself.

1. Sign in through Remote Desktop to the account running Palverse Agent. Close the web viewer and wait for work to finish.
2. In the Windows tray app, confirm the pairing and choose **Allow automatically** only if you trust the workspace and its allowed agents.
3. Under **Unattended VPS**, choose **Move desktop to console and disconnect RDP**. Review the warning and approve the Windows prompt.
   The RDP client disconnects. You can turn off your own computer.
4. In Palverse, open **Computers**. Allow one polling cycle for **Console session** to appear. Open the desktop to verify a fresh frame.
5. To return, reconnect as the same user. Repeat the handoff before leaving RDP again. To end access, pause the agent and lock Windows.

This uses [Microsoft's interactive UI testing guidance](https://learn.microsoft.com/en-us/azure/devops/pipelines/test/ui-testing-considerations?view=azure-devops).
It moves only the current RDP session. A separate occupied console, unavailable display or insufficient permissions can prevent handoff.
A console session label describes the session location, not whether the screen is unlocked. Lock, sign-out, a secure prompt, or a reboot
can interrupt interactive work. After a restart, sign in again. **Open Palverse Agent at login** starts the app after sign-in.
The agent never saves a Windows password or configures automatic logon.

## Windows PowerShell (command line, no app)

`windows/palverse-agent.ps1` installs and manages the same core without the app, for the current Windows user, without an
administrator. In Palverse choose **Add a computer → Windows PowerShell** and copy the commands, or:

```powershell
$script = "$env:TEMP\palverse-agent.ps1"
Invoke-WebRequest -UseBasicParsing https://palverse.io/download/palverse-agent.ps1 -OutFile $script
powershell -ExecutionPolicy Bypass -File $script install -Code CODE
```

Run without arguments, the script installs, asks for the pairing code and starts the agent. A `palverse_agent.py` (0.9.3 or later)
in the same folder is used instead of downloading it.

It puts Python (from python.org, SHA-256 checked; same version as the app) and the agent in `%LOCALAPPDATA%\Palverse Agent CLI` and
adds `palverse-agent` to the user's PATH. `palverse-agent` runs in the terminal and asks there before each action; no answer in
two minutes is a Deny. With `-Background` the installer sets `mode auto` and runs the headless worker hidden, now and at each
sign-in (HKCU Run entry); it offers command and file jobs only. Screenshots need the app.

```powershell
palverse-agent start | stop | restart | logs | update | uninstall
palverse-agent autostart on | off
palverse-agent status | doctor | mode ask|auto | folders | proxy URL | pair CODE | unpair
```

The command line keeps its own pairing and settings in `%LOCALAPPDATA%\Palverse Agent CLI\config`.
It can run alongside the app when each connects to a different server. The
command line does not update itself: use `palverse-agent update`. The background copy runs only while the user is signed in, and
one started over SSH ends with that SSH session. Keep the script plain ASCII and compatible with Windows PowerShell 5.1.

## Headless Linux VPS service

On a Linux VPS with systemd and Python 3.9+, install from a checkout of this repository:

```sh
sudo ./desktop-agent/linux/install_service.sh
```

In Palverse, open **Agent Settings → Capabilities → Computers → Add a computer**. Use the resulting code to pair
under the dedicated service account. Enabling `auto` authorizes paired agents to run commands and work with files
without an interactive approval prompt.

```sh
sudo -H -u palverse-agent /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py pair CODE --name "Linux VPS"
sudo -H -u palverse-agent /opt/palverse-agent/python /opt/palverse-agent/palverse_agent.py mode auto
sudo systemctl enable --now palverse-desktop-agent.service
```

The service polls Palverse over HTTPS and serves no local settings UI. It supports `info`, shell commands
(`/bin/sh`), and file listing, reading, and writing. Commands run as `palverse-agent`, starting in
`/var/lib/palverse-agent/Palverse` by default. Folder settings constrain file operations. Shell commands have the
access granted to the service account by Linux and systemd. The unit gives it write access to its state directory
and private temporary directories. Desktop jobs are denied. Jobs that need approval are denied in `ask` mode.

```sh
sudo systemctl status palverse-desktop-agent.service
sudo journalctl -u palverse-desktop-agent.service -f
sudo systemctl stop palverse-desktop-agent.service
```

To upgrade, rerun the installer and restart `palverse-desktop-agent.service`. The installer preserves the pairing
and files in `/var/lib/palverse-agent`. To retire the agent, disable the unit with
`sudo systemctl disable --now palverse-desktop-agent.service` and remove the device in Palverse.

## Remote Chrome service on Linux

Remote Chrome is a separate paired device on the VPS. It captures public HTTPS pages in a fresh Chrome
session and returns the title, URL, visible text, and optional PNG. It can run alongside the command service
and the existing Selenium Grid skill. Agent Settings controls which agents can use this device.

Install Chrome or Chromium and the Python 3.9+ venv package on your distribution first. The service needs
Chrome's Linux sandbox to work. It looks for `google-chrome`, `chromium`, or `chromium-browser` on PATH.
Set `PALVERSE_CHROME_BIN` in a systemd override if you use a different binary path.

```sh
sudo ./desktop-agent/linux/install_service.sh remote-chrome
sudo -H -u palverse-chrome /opt/palverse-remote-chrome/venv/bin/python /opt/palverse-remote-chrome/palverse_agent.py pair CODE --name "Remote Chrome"
sudo -H -u palverse-chrome /opt/palverse-remote-chrome/venv/bin/python /opt/palverse-remote-chrome/palverse_agent.py mode auto
sudo systemctl enable --now palverse-remote-chrome.service
sudo journalctl -u palverse-remote-chrome.service -f
```

Use a fresh pairing code from **Agent Settings → Capabilities → Computers → Add a computer**. Once the service
connects, the Computers tool lists it as **Remote Chrome**. The service supports page capture and device info.
Its browser has a separate service account and uses an ephemeral loopback proxy for public HTTPS connections
on port 443, including redirects and subresources. Sites must be reachable over IPv4.

Deploy the updated Palverse API and the Computers skill (`skills/desktop`) before sending capture jobs.
From the agent's workspace, use `python3 <desktop-skill-dir>/desktop.py chrome DEVICE URL --screenshot`.
The Selenium Grid skill continues to handle persistent sessions, sign-ins, and JavaScript commands.

## Release

the deploy script copies `palverse_agent.py` and `windows/palverse-agent.ps1` to `/download/`; the first is at `https://palverse.io/download/palverse_agent.py` (served without a login) with the site. Bump `VERSION` on
every change; Palverse shows each computer's version. Native app packages are built separately; build the Windows exes before deploying and the Windows app updates itself
from them. Signed builds and auto-update for macOS are future work.
Tests: `python3 desktop-agent/test_agent.py`, `python3 desktop-agent/test_ui.py`.
