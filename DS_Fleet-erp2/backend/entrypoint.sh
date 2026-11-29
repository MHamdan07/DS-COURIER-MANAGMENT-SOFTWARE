#!/usr/bin/env sh
set -e

# If RUN_MIGRATIONS is set to 'true', execute database migrations
if [ "$RUN_MIGRATIONS" = "true" ]; then
    echo "[Momentum Entrypoint] RUN_MIGRATIONS=true. Executing database migrations..."
    python manage.py migrate --noinput
fi

# Gunicorn start handler reading from environment with safe defaults
if [ "$1" = "gunicorn" ]; then
    shift
    if [ "$1" = "config.wsgi:application" ]; then
        shift
    fi
    exec gunicorn config.wsgi:application \
        --bind "0.0.0.0:8000" \
        --worker-class gthread \
        --workers "${GUNICORN_WORKERS:-3}" \
        --threads "${GUNICORN_THREADS:-4}" \
        --timeout "${GUNICORN_TIMEOUT:-60}" \
        --keep-alive "${GUNICORN_KEEPALIVE:-95}" \
        --access-logfile - \
        "$@"
fi

# Execute the container command (e.g. Celery Worker, Celery Beat)
exec "$@"
