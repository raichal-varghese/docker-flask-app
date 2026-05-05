# syntax=docker/dockerfile:1.6
#
# Multi-stage Dockerfile for the Flask Task API.
# Stage 1 (builder) installs dependencies into a dedicated prefix.
# Stage 2 (runtime) is a slim image that copies only what's needed.
# This keeps the final image small and free of build toolchain.

# --------- Stage 1: builder ----------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Build deps for psycopg2 (compiled against libpq)
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /install
COPY requirements.txt .
RUN pip install --prefix=/install/deps -r requirements.txt


# --------- Stage 2: runtime ----------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/local/bin:$PATH"

# Only the runtime libpq is needed — not the -dev headers
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Create a non-root user for the app to run as
RUN useradd --create-home --shell /bin/bash appuser

# Copy installed Python deps from the builder stage
COPY --from=builder /install/deps /usr/local

WORKDIR /app
COPY --chown=appuser:appuser . .

USER appuser

EXPOSE 5000

# Container-level health check; Compose reads this for `service_healthy` waits
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:5000/healthcheck || exit 1

# Gunicorn for production; 4 workers is a sensible default for small VMs
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "4", \
     "--access-logfile", "-", "--error-logfile", "-", "wsgi:app"]


#demo app