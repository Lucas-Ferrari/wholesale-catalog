#!/bin/sh
# Container start (research.md §5–6):
#   1. restore the database from the replica if the volume is empty
#   2. migrate + create the cache table
#   3. run gunicorn, supervised by `litestream replicate` when a replica is configured
set -eu

if [ -z "${SECRET_KEY:-}" ]; then
  echo "FATAL: SECRET_KEY is not set. Refusing to start." >&2
  exit 1
fi

DATA_DIR="${DATA_DIR:-/data}"
export DATA_DIR
mkdir -p "$DATA_DIR/media"
DB_PATH="$DATA_DIR/db.sqlite3"

GUNICORN="gunicorn config.wsgi:application \
  --bind 0.0.0.0:${PORT:-8000} \
  --worker-class gthread --workers 2 --threads 4 \
  --access-logfile - --error-logfile -"

if [ -n "${LITESTREAM_REPLICA_URL:-}" ]; then
  litestream restore -config /etc/litestream.yml -if-db-not-exists -if-replica-exists "$DB_PATH"
else
  case "$(echo "${DEBUG:-false}" | tr '[:upper:]' '[:lower:]')" in
    1|true|yes|on) ;;
    *)
      echo "################################################################" >&2
      echo "WARNING: LITESTREAM_REPLICA_URL is empty. The database is NOT being" >&2
      echo "backed up. Set it before storing real data (research.md §5)." >&2
      echo "################################################################" >&2
      ;;
  esac
fi

python manage.py migrate --noinput
python manage.py createcachetable

# Opt-in demo data (10 shoes + one link). Safe to leave on: it skips if demo data exists.
if [ "${SEED_DEMO:-false}" = "true" ]; then
  python manage.py seed_demo
fi

if [ -n "${LITESTREAM_REPLICA_URL:-}" ]; then
  exec litestream replicate -config /etc/litestream.yml -exec "$GUNICORN"
else
  # shellcheck disable=SC2086
  exec $GUNICORN
fi
