# Install Palverse on a VPS

This guide puts Palverse on your own Linux server with HTTPS, step by step. It takes about 10 minutes. One command does the work:
it installs Docker, downloads Palverse, downloads its ready-made images, makes every password and key, and gets an HTTPS
certificate. Your data stays on your server.

For your own computer, other options and what each optional feature needs, see [self-hosting.md](self-hosting.md).

## 1. What you need

| Item | Details |
| --- | --- |
| A Linux VPS | Ubuntu or Debian is easiest. Intel/AMD or ARM both work. About 2 CPUs and 4 GB of RAM to start; more if your agents do heavy work. |
| A domain | For example `team.example.com`, where you can add a DNS record. |
| SSH access | A user that is `root` or can use `sudo`. |

## 2. Point the domain at the server

At your DNS provider, add an **A record**: name `team` (or the full `team.example.com`), value your server's public IP address.
Check it from your computer; it should print the server's IP:

```bash
dig +short team.example.com
```

DNS changes can take a few minutes to arrive. If you use Cloudflare, set the record to **DNS only** (grey cloud) for the install.

## 3. Open ports 80 and 443

Caddy, which Palverse uses for HTTPS, needs both ports to get and renew the certificate. If your provider has a firewall panel,
allow TCP **80** and **443** there. On Ubuntu with `ufw` turned on, also run:

```bash
sudo ufw allow 80/tcp && sudo ufw allow 443/tcp
```

## 4. Install

Log in to the server over SSH, then run, with your own domain:

```bash
curl -fsSL https://raw.githubusercontent.com/divinahub/palverse/main/install.sh | bash -s -- --domain team.example.com
```

It installs Palverse in `~/palverse`, starts it and sets it up as a system service that starts again after a reboot. When it is
done, it prints the address and a one-time **setup token**. Copy the token.

## 5. Create your account

1. Open `https://team.example.com/setup`. The certificate is made on this first visit, so it can take a few seconds.
2. Enter the setup token, your email, a password and your workspace name. You are now the owner.
3. **Getting started** in the app adds a brain: an OpenAI or Anthropic API key, or sign in with Claude Code or Codex. Give it to
   your agents and say hello.
4. Invite your team from **Members**: each person gets a one-time link to set a password.

## 6. Everyday commands

Run these on the server:

| To do this | Run |
| --- | --- |
| See if it is running | `palverse status` |
| Get the newest version (your data is kept) | `palverse update` |
| Start, stop or restart | `palverse start`, `palverse stop`, `palverse restart` |
| See what it is doing | `palverse logs` |
| Remove it and its data for good | `palverse uninstall` (asks first) |

Settings live in `~/palverse/.env` and secrets in `~/palverse/data/secrets`. Keep both private. The database and files are in
Docker volumes on the server.

## 7. If something goes wrong

| You see | What to do |
| --- | --- |
| The browser warns about the certificate, or the page does not open | Check that `dig +short team.example.com` gives the server's IP and that ports 80 and 443 are open, then `palverse restart` and open the address again. |
| `palverse logs` shows Caddy cannot use port 80 or 443 | Another web server (nginx, Apache) already uses them. Stop it, or put Palverse behind it: see "Your own reverse proxy" in the [README](../README.md#https). |
| "No published images for this version yet: building them here instead" | Nothing is wrong: the images for the newest version are still being published, so the server builds them itself. It takes a few minutes longer. |
| It stopped during the install | It prints why and the last lines of the log. Fix that, then run the same install command again: it keeps what is already done. |
| Anything else | `palverse logs` shows what Palverse is doing. Open an issue on GitHub with what you ran and what it printed. |

Installed it with `--ip`, or on a computer, and want a domain now? The README explains how to
[move an existing install to a domain](../README.md#https) without losing data.
