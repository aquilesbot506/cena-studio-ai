FROM ghcr.io/astral-sh/uv:0.13.9 AS uvbin
FROM node:22-bookworm-slim
COPY --from=uvbin /uv /uvx /usr/local/bin/
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv ffmpeg git ca-certificates unzip fontconfig fonts-dejavu-core fonts-liberation \
    libasound2 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdbus-1-3 libdrm2 libgbm1 libglib2.0-0 \
    libgtk-3-0 libnspr4 libnss3 libx11-6 libx11-xcb1 libxcb1 libxcomposite1 libxdamage1 libxext6 \
    libxfixes3 libxkbcommon0 libxrandr2 libxshmfence1 && rm -rf /var/lib/apt/lists/*
RUN npm install -g @anthropic-ai/claude-code@2.1.322 hyperframes@0.8.231
ENV HOME=/home/node UV_PYTHON_DOWNLOADS=never HYPERFRAMES_NO_TELEMETRY=1
COPY --chown=node:node editor-video /home/node/.claude/skills/editor-video
COPY --chown=node:node hyperframes-cli /home/node/.claude/skills/hyperframes-cli
COPY --chown=node:node media-use /home/node/.claude/skills/media-use
USER node
RUN cd /home/node/.claude/skills/editor-video && uv sync --locked --python /usr/bin/python3
RUN hyperframes browser ensure
WORKDIR /work
