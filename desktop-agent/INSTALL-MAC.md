# Install Palverse Agent on your Mac

Palverse Agent lets your Palverse AI agents use this Mac with your permission: run a command, read and write files in folders
you choose, and take screenshots. It works on macOS 13 (Ventura) and later, including macOS 14 (Sonoma), on Apple silicon and
Intel Macs.

There are two ways to install it. Pick one:

| Way | Best for | You need |
| --- | --- | --- |
| [A. The Mac app](#option-a-install-the-mac-app) | Most people | [`Palverse-Agent-mac.dmg`](https://github.com/divinahub/palverse/releases/latest/download/Palverse-Agent-mac.dmg) (50 MB) |
| [B. Terminal](#option-b-install-from-github-in-terminal) | Technical users, and Macs nobody sits at | Python 3.9 or later |

Both need a pairing code. In Palverse, open **Agent Settings** for the agent that should use your Mac, then
**Capabilities → Computers → Add a computer**. Keep the code ready.

For Windows and Linux, and for checking an install, see the [installation SOP](INSTALL-SOP.md).

## Option A: install the Mac app

The app sits in the menu bar and asks you before an agent does anything. It is signed and notarized by Apple, so macOS opens
it without warnings.

1. Delete any older copy first: look in Applications, Downloads and Desktop for **Palverse Agent** or **Palverse-Agent-mac**,
   and move them to the Trash.
2. Download [`Palverse-Agent-mac.dmg`](https://github.com/divinahub/palverse/releases/latest/download/Palverse-Agent-mac.dmg) from the
   [latest Palverse Agent release](https://github.com/divinahub/palverse/releases/latest). Use that original file,
   not one that was zipped again or forwarded through a chat app.
3. Double-click the DMG. A window opens with **Palverse Agent** and an **Applications** folder.
4. Drag **Palverse Agent** onto **Applications**. Then eject the DMG.
5. Open **Palverse Agent** from your Applications folder, not from the DMG window. If macOS asks whether to open an app
   downloaded from the internet, click **Open**.
6. Click the Palverse icon in the menu bar, then **Settings…**. Enter your pairing code and wait until it says **Online**.
7. In Settings, turn on **Open Palverse Agent at login** so it starts again after a restart.

To check that it works, ask your agent in Palverse: "run echo hello on my Mac". Your Mac shows a dialog: choose **Allow once**.

## Option B: install from GitHub in Terminal

The agent is one Python file, [`desktop-agent/palverse_agent.py`](palverse_agent.py). Nothing else is installed.

1. Open **Terminal** (Applications → Utilities → Terminal).
2. Check Python: type `python3 --version`. It must say 3.9 or later. If macOS offers to install the **Command Line Tools**,
   click **Install** and wait, then check again.
3. Download the agent into its own folder:

   ```bash
   mkdir -p ~/palverse-agent && cd ~/palverse-agent
   curl -fsSLO https://raw.githubusercontent.com/divinahub/palverse/main/desktop-agent/palverse_agent.py
   ```

4. Pair it with your code (replace `CODE`). On a self-hosted Palverse, add `--server https://your-palverse.example`:

   ```bash
   python3 palverse_agent.py pair CODE
   ```

5. Make it start by itself at every login and restart if it stops:

   ```bash
   python3 palverse_agent.py service on
   ```

6. Confirm that it is running. It should say **Installed, running**:

   ```bash
   python3 palverse_agent.py service status
   ```

You can now close Terminal. Keep the folder `~/palverse-agent` where it is: the service runs the file from there. If you move
it, run `service on` again.

The service starts when someone logs in to the Mac. For a Mac that restarts with nobody at it, turn on
**System Settings → Users & Groups → Automatically log in as**. macOS hides that option while FileVault is on.

## Permissions and everyday use

Remote Control starts off. Chat and pairing need no Accessibility or Screen Recording permission.
To let agents use this Mac’s screen, mouse and keyboard, open **Settings → Remote Control** and turn on
**Enable Remote Control**. The Terminal service has the same switch on its local settings page.
Allow **Accessibility** for mouse and keyboard input and **Screen Recording** for screenshots.
Use **Ask macOS** to retry a permission or **Open Settings** to review it. Restart only if macOS asks.
Turning Remote Control off blocks new desktop actions. Commands, file access and local tools are managed separately.

By default, agents may only use the folder `~/Palverse`, and your Mac asks Allow or Deny before each action.

| To do this | App (Option A) | Terminal (Option B) |
| --- | --- | --- |
| See if it is online | Menu-bar icon | `python3 palverse_agent.py status` |
| Let agents use another folder | Settings → Access | `python3 palverse_agent.py folders add ~/Documents` |
| Stop the Allow / Deny dialog | Settings → Access | `python3 palverse_agent.py mode auto` |
| Find out why it cannot connect | Settings | `python3 palverse_agent.py doctor` |
| Remove it | Quit from the menu bar, move the app to the Trash | `python3 palverse_agent.py service off`, then delete `~/palverse-agent` |

After removing it, also remove the computer in Palverse (**Agent Settings → Computers**). That revokes its access immediately.

## When an agent needs a password

Never send a password in the chat. When an agent must sign in somewhere for you, such as a website or your Mac's login, it
sends you a secure link instead. In Telegram, Palverse deletes a message that looks like a password.

1. The agent sends a link that contains `/api/secret/`, on your Palverse's own address. Open it.
2. Check that the page title names what you expect, for example **Password for Shopee sign-in**. Type the password and click
   **Save securely**.
3. The chat shows **Password for … received**. Tell the agent you are done.
4. The agent types the password into the sign-in box. It never sees the password, and on your Mac the Allow dialog says
   **type the password for …**, not the password itself.

Each link works once, and the password is kept for 30 minutes. Palverse keeps it encrypted for that agent only, then deletes
it. If the time runs out, ask the agent for a new link.

## Troubleshooting

| You see | What to do |
| --- | --- |
| "Palverse Agent is damaged and can't be opened" | The copy was changed on the way, often by a chat app or by zipping it again. Move it to the Trash and install from the original DMG. |
| "can't be opened because Apple cannot check it" | You have an old build. Delete every copy and install the DMG from the [release](https://github.com/divinahub/palverse/releases/latest). |
| The app opens, then quits straight away | Quit any other Palverse Agent first, including one started in Terminal: only one copy runs at a time. |
| It stays offline | Run `python3 palverse_agent.py doctor` (Terminal), or open Settings in the app. It says what blocks the connection. |
| Screenshots are black or clicks do nothing | Switch on Screen Recording and Accessibility (see [Permissions](#permissions-and-everyday-use)), then restart the agent. |
| `service on` says "Pair first" | Run `python3 palverse_agent.py pair CODE` with a new code, then `service on` again. |
| The password link says "This link is closed" | It was already used or is more than 30 minutes old. Ask the agent for a new link. |

Still stuck? Send your Palverse team a photo of the message, your macOS version (Apple menu → About This Mac), and whether your
Mac has an Apple or Intel chip. For the Terminal install, include the last lines of `~/Library/Logs/Palverse Agent.log`.
