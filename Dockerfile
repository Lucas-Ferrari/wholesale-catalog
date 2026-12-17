# One image, one process (constitution I). research.md §4–6, §17.
FROM python:3.14-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    DATA_DIR=/data

# uv from its official image; Litestream 0.5.21 release binary (versions pinned, research.md §1).
COPY --from=ghcr.io/astral-sh/uv:0.13.17 /uv /usr/local/bin/uv
ARG LITESTREAM_VERSION=0.5.21
ARG TARGETARCH
RUN set -eux; \
    apt-get update; apt-get install -y --no-install-recommends ca-certificates curl; \
    case "${TARGETARCH:-amd64}" in amd64) arch=x86_64 ;; arm64) arch=arm64 ;; *) echo "unsupported $TARGETARCH"; exit 1 ;; esac; \
    curl -fsSL "https://github.com/benbjohnson/litestream/releases/download/v${LITESTREAM_VERSION}/litestream-${LITESTREAM_VERSION}-linux-${arch}.tar.gz" \
      | tar -xz -C /usr/local/bin litestream; \
    apt-get purge -y curl; apt-get autoremove -y; rm -rf /var/lib/apt/lists/*; \
    litestream version

WORKDIR /app

# Dependencies first (cached layer), exactly as locked.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
COPY litestream.yml /etc/litestream.yml

# Static files are collected at build time; the settings fallback key is enough for this step.
RUN python manage.py collectstatic --noinput \
    && chmod +x docker-entrypoint.sh \
    && mkdir -p /data

# Runs as root on purpose: Railway mounts volumes owned by root, so a non-root user couldn't
# write /data. Revisit (start as root, chown /data, drop privileges) once verified on Railway.
EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
