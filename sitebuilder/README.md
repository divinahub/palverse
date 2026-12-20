# Agent host

The agent host (`service/agent_host.py`, `service/remote_agents.py`) runs the agents' brains (Claude Code, Codex, Fireworks AI),
their sessions, workspaces and skills. Palverse's API is its only client (bearer token). In the self-hosted bundle it is the
`agent` container (`agent-host/Dockerfile`); turns run there as user 10001 (`RA_SANDBOX_MODE=inplace`). To host workspaces
for other people, run it on its own server with the gVisor sandbox below.

## Agent sandbox (customer workspaces)
Agent turns of customer workspaces (Palverse sends `brain.sandbox`; our own workspaces still run on the host) run in a throwaway
container per turn, like builder jobs: image `palverse-agent` (`agent-image/`: Claude Code, python3, git, node, curl, ffmpeg…),
`--runtime=runsc`, `--read-only` root, tmpfs `/tmp` and home, `--cap-drop ALL`, `no-new-privileges`, 1 GB RAM, 1 CPU, 512 pids,
user 10001. Mounted at the same paths: only that agent's folder `data/agents/<tenant>/<staff>` (rw), the skills (ro) and its own
MCP config (ro). Secrets come in a 0600 env file, never on the command line. Network `palverse-agents` (`bin/agent-firewall.sh`,
`systemd/palverse-agent-fw.service`): its own bridge, no traffic between containers, internet only (private ranges, this host and
its ports dropped); DNS from `conf/agent-resolv.conf` (gVisor cannot use Docker's DNS). Skills that need host files or our shared
secrets (remote Chrome, the shared Buffer key) are left out of sandboxed sessions. `RA_SANDBOX_IMAGE` unset = no sandbox here:
customer agent turns are then refused, never run on the host. A brain shared by Palverse cannot run in a customer sandbox (its login
token would be readable there); customers use brains from their own pool.

```bash
scp -r agent-image root@agent-host:/opt/palverse-sitebuilder/src/
scp conf/agent-resolv.conf root@agent-host:/opt/palverse-sitebuilder/conf/
scp bin/agent-firewall.sh root@agent-host:/opt/palverse-sitebuilder/bin/
scp systemd/palverse-agent-fw.service root@agent-host:/etc/systemd/system/
ssh root@agent-host 'cd /opt/palverse-sitebuilder && docker build -t palverse-agent src/agent-image \
  && systemctl daemon-reload && systemctl enable --now palverse-agent-fw \
  && echo RA_SANDBOX_IMAGE=palverse-agent > secrets/sandbox.env'   # then restart the agent host (uvicorn agent_host:app)
```
