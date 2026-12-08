# syntax=docker/dockerfile:1.7

# --- Stage 1: Build Production React + Three.js + Plotly SPA ---
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


# --- Stage 2: Production Python 3.12 + Manifold3D + FastAPI Runtime ---
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    HOST=0.0.0.0 \
    PORT=8765 \
    WORKERS=2 \
    NO_BROWSER=1

WORKDIR /app

# Install uv from official static image
COPY --from=ghcr.io/astral-sh/uv:0.6 /uv /usr/local/bin/uv

# Install locked Python runtime dependencies (prebuilt wheels, no dev tools)
COPY pyproject.toml uv.lock README.md ./
COPY src/ ./src/
RUN uv sync --frozen --no-dev

# Copy application entrypoint, examples, and built frontend bundle
COPY start.py ./
COPY examples/ ./examples/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# Run as non-root user with writable data dir for FreeCAD imports & custom drivers
RUN useradd --create-home --shell /bin/sh appuser \
    && mkdir -p /home/appuser/.local/share/speaker-analyzer \
    && chown -R appuser:appuser /app /home/appuser/.local

USER appuser

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8765\")}/api/health', timeout=3)" || exit 1

CMD ["sh", "-c", ".venv/bin/uvicorn speaker_sim.api:app --host 0.0.0.0 --port ${PORT:-8765} --workers ${WORKERS:-2} --proxy-headers --forwarded-allow-ips='*'"]
