#!/bin/bash
# Agent sandbox network (service/remote_agents.py, RA_SANDBOX_NET): sandboxed agent turns may reach the public internet only.
# palverse-agents: its own bridge with no traffic between containers (icc off). Dropped: private, loopback, link-local (cloud metadata),
# carrier-NAT and multicast ranges, this host's own addresses, and everything sent to this host (INPUT).
# Re-applied by palverse-agent-fw.service after docker starts (Docker recreates DOCKER-USER on restart).
set -euo pipefail
NET=${RA_SANDBOX_NET:-palverse-agents}; SUB=${RA_SANDBOX_SUBNET:-172.30.0.0/24}
docker network inspect "$NET" >/dev/null 2>&1 || docker network create --driver bridge --subnet "$SUB" \
  -o com.docker.network.bridge.enable_icc=false -o com.docker.network.bridge.name=pv-agents "$NET" >/dev/null
iptables -N PV-AGENT 2>/dev/null || iptables -F PV-AGENT
for d in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 127.0.0.0/8 169.254.0.0/16 100.64.0.0/10 0.0.0.0/8 224.0.0.0/4 240.0.0.0/4; do
  iptables -A PV-AGENT -d $d -j DROP
done
for ip in $(hostname -I); do [[ $ip == *:* ]] || iptables -A PV-AGENT -d "$ip" -j DROP; done   # this host's IPv4 addresses (the agent network has no IPv6)
iptables -A PV-AGENT -j RETURN
iptables -C DOCKER-USER -s "$SUB" -j PV-AGENT 2>/dev/null || iptables -I DOCKER-USER 1 -s "$SUB" -j PV-AGENT
iptables -C INPUT -s "$SUB" -j DROP 2>/dev/null || iptables -I INPUT 1 -s "$SUB" -j DROP   # nothing on this host (service, gateway, ssh)
echo "PV-AGENT rules applied ($NET $SUB)"
