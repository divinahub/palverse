# palverse-fb: read-only Facebook group reader (headless Chromium). Sessions in /sessions (cookies.json 0600), token in /secrets.
FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && PLAYWRIGHT_BROWSERS_PATH=/ms-playwright playwright install --with-deps chromium \
 && apt-get update && apt-get install -y --no-install-recommends xvfb xauth \
 && rm -rf /var/lib/apt/lists/*
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
COPY app.py .
USER 1000:1000
# headed Chromium under a virtual display (like xvfb-run); app.py starts Xvfb itself
ENV FB_HEADLESS=0
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8796", "--no-server-header", "--no-access-log"]
