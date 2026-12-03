# ENTERPRISE 360 V2 - production image
#
# Two stages: a builder that installs wheels into a virtualenv, and a slim runtime
# that carries only the virtualenv and the code. The container runs as a non-root
# user, ships a healthcheck against the API's liveness route, and keeps the
# PostgreSQL data directory out of the image (the database is a separate service).

FROM python:3.11-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY requirements.lock ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.lock

FROM python:3.11-slim AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    E360_LOG_FORMAT=json \
    E360_LOG_LEVEL=INFO
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 appuser
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY --chown=appuser:appuser src ./src
COPY --chown=appuser:appuser application ./application
COPY --chown=appuser:appuser dashboards ./dashboards
COPY --chown=appuser:appuser database ./database
COPY --chown=appuser:appuser sql ./sql
COPY --chown=appuser:appuser models ./models
COPY --chown=appuser:appuser reports ./reports
COPY --chown=appuser:appuser data/synthetic ./data/synthetic
COPY --chown=appuser:appuser deploy/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY --chown=appuser:appuser Makefile README.md ./
RUN chmod +x /usr/local/bin/entrypoint.sh && mkdir -p /app/data/raw /app/data/synthetic \
    && chown -R appuser:appuser /app/data
USER appuser
EXPOSE 8000 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:${PORT:-8000}/health || exit 1
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["api"]
