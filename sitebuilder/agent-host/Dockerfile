# The agent of the self-hosted bundle (docker-compose.prod.yml, service `agent`; build context: the repo root, see .dockerignore).
# Claude Code and Codex brains, their sign-in, the agents' workspaces and skills (sitebuilder/service/agent_host.py). The same tools as
# the gVisor sandbox image (../agent-image). Turns run in this container as user 10001 (RA_SANDBOX_MODE=inplace). Data: /data (a volume).
FROM node:22-slim
ARG CLAUDE_CODE_VERSION=2.1.312
ARG CODEX_VERSION=0.163.0
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates python3 python3-pip python3-venv git curl wget jq ffmpeg imagemagick procps dnsutils iputils-ping zip unzip tini \
      python3-pil python3-numpy fonts-noto-core fonts-noto-color-emoji \
 && rm -rf /var/lib/apt/lists/* \
 && npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} @openai/codex@${CODEX_VERSION} && npm cache clean --force \
 && useradd -u 10001 -m -d /home/agent -s /bin/bash agent \
 && mkdir -p /data /opt/palverse && chown 10001:10001 /data
COPY sitebuilder/service/requirements.txt /opt/palverse/service/requirements.txt
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r /opt/palverse/service/requirements.txt
# The agents' own browser (skills/browser): headless Chromium through Playwright, for both Pythons a skill runs with (this venv for
# Claude Code's Bash, /usr/bin/python3 for Codex's skill bridge). Same version as the crawler (../crawler).
ARG PLAYWRIGHT_VERSION=1.64.1
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
RUN /opt/venv/bin/pip install --no-cache-dir playwright==${PLAYWRIGHT_VERSION} \
 && pip3 install --no-cache-dir --break-system-packages playwright==${PLAYWRIGHT_VERSION} \
 && /opt/venv/bin/playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/* && chmod -R a+rX /opt/ms-playwright
COPY sitebuilder/service/ /opt/palverse/service/
COPY skills/ /opt/palverse/skills/
RUN rm -r /opt/palverse/skills/insights /opt/palverse/skills/transcriber /opt/palverse/skills/video-maker /opt/palverse/skills/remote-chrome /opt/palverse/skills/images /opt/palverse/skills/speech /opt/palverse/skills/drive  # palverse.io's apps and its Selenium Grid: not in the bundle
ENV PATH=/opt/venv/bin:$PATH RA_HOME=/data SB_HOME=/data RA_BRAIN_PROFILES=/data/brains RA_SKILLS_DIR=/opt/palverse/skills \
    RA_SANDBOX_MODE=inplace \
    DISABLE_AUTOUPDATER=1 DISABLE_TELEMETRY=1 DISABLE_ERROR_REPORTING=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    PIP_USER=1 PIP_BREAK_SYSTEM_PACKAGES=1 NPM_CONFIG_PREFIX=/home/agent/.npm-global PYTHONUNBUFFERED=1
USER agent
WORKDIR /opt/palverse/service
EXPOSE 8791
HEALTHCHECK --interval=15s --timeout=5s --retries=20 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8791/health', timeout=4)"
ENTRYPOINT ["tini", "--"]
CMD ["uvicorn", "agent_host:app", "--host", "0.0.0.0", "--port", "8791"]
