# Agent turns of customer workspaces (and every Codex agent turn: codex is the entrypoint then): one throwaway container of this image per turn, under gVisor (runsc), started by
# service/remote_agents.py (sandbox_cmd). It sees only that agent's folder (rw), the skills (ro) and its own MCP config, as user 10001,
# on the palverse-agents network (bin/agent-firewall.sh: internet only). The tools match the console's Shell command groups.
# Chromium's system libraries (Playwright install-deps), Pillow, numpy and fonts: for skill packs that render video in headless
# Chromium (docs/agent-skills.md → Skill packs); the browser itself is fetched into the pack by its setup.
FROM node:22-slim
ARG CLAUDE_CODE_VERSION=2.1.312
ARG CODEX_VERSION=0.163.0
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates python3 python3-pip python3-venv git curl wget jq ffmpeg imagemagick procps dnsutils iputils-ping zip unzip \
 && npx -y playwright@1.58.0 install-deps chromium \
 && apt-get install -y --no-install-recommends python3-pil python3-numpy fonts-noto-core fonts-noto-color-emoji \
 && rm -rf /var/lib/apt/lists/* /root/.npm \
 && npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} @openai/codex@${CODEX_VERSION} && npm cache clean --force \
 && useradd -u 10001 -m -d /home/agent -s /bin/bash agent
ENV DISABLE_AUTOUPDATER=1 DISABLE_TELEMETRY=1 DISABLE_ERROR_REPORTING=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    PIP_USER=1 PIP_BREAK_SYSTEM_PACKAGES=1 NPM_CONFIG_PREFIX=/home/agent/.npm-global
USER agent
WORKDIR /home/agent
ENTRYPOINT ["claude"]
