# --- build the React UI ---
FROM node:22-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- the app ---
FROM python:3.12-slim

LABEL org.opencontainers.image.title="Bambu Timelapse Manager" \
      org.opencontainers.image.description="Saves the timelapse videos of Bambu Lab printers and shows them in a web app. Runs as one Docker container." \
      org.opencontainers.image.source="https://github.com/zachi40/bambu-timelapse-manager" \
      org.opencontainers.image.licenses="MIT"

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py ftp_client.py mqtt_watch.py tunnel_client.py processing.py notifier.py db.py store.py service.py webapp.py migrate_to_server.py ./
COPY --from=ui /ui/dist ./frontend/dist

ENV PYTHONUNBUFFERED=1 \
    TLM_DATA_DIR=/data \
    TLM_VIDEOS_DIR=/timelapse \
    TLM_IMPORT_CONFIG=/config/config.json
VOLUME ["/timelapse", "/data"]
EXPOSE 8080

# The web app. The command-line tool is still inside the image: python main.py --help
CMD ["uvicorn", "webapp:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
