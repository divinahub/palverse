FROM python:3.12-slim
WORKDIR /srv
# v198: ffmpeg renders Video Maker MP4s; Noto fonts draw subtitles in Latin/Vietnamese, CJK, Thai, Arabic and Hindi
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-noto-core fonts-noto-cjk && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY blobstore.py insights_sharing.py transcript_agent.py remote_agents.py staff_wiring.py automations.py mcp_pool.py app.py fbpost.py protocol.py departments.py staff_status.py video_render.py tenant_admin.py backups_admin.py system_settings.py tool_accounts.py google_drive.py data_tools.py chrome_tool.py agent_manage.py agent_ask.py agent_calendar.py agent_issues.py resource_limits.py webhooks.py sheet_watch.py public_files.py workspace_files.py devices.py desktop_view.py composio.py netsafe.py accounts.py direct_brain.py onboarding.py app_chat.py ./
# /app (bots.json, login.html), /site and /secrets are mounted read-only at runtime
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "80", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header", "--no-date-header"]
