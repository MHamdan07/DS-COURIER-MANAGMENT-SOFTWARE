# =============================================================================
# Momentum Logistics ERP 2.0 — Backend Dockerfile
# Multi-purpose image for Django Web API, Celery Worker, and Celery Beat
# =============================================================================

FROM python:3.13-slim

# Prevent Python from writing .pyc files and buffer stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    PORT=8000

WORKDIR /app

# Install system runtime dependencies (curl for container healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root application user
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser

# Install Python dependencies
COPY requirements/base.txt /app/requirements/base.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/requirements/base.txt

# Copy application code
COPY . /app/

# Ensure entrypoint is executable and directory permissions are set
RUN chmod +x /app/entrypoint.sh && \
    mkdir -p /app/staticfiles && \
    chown -R appuser:appuser /app

# Run collectstatic at build time using dummy non-secret build arguments
RUN DJANGO_SETTINGS_MODULE=config.settings.prod \
    DJANGO_SECRET_KEY="build-time-dummy-secret-key-for-collectstatic" \
    DATABASE_URL="postgresql://build:build@localhost:5432/build" \
    SUPABASE_URL="https://build.supabase.co" \
    SUPABASE_SERVICE_ROLE_KEY="build-dummy-key" \
    APP_BASE_URL="http://localhost:8000" \
    DJANGO_ALLOWED_HOSTS="localhost,127.0.0.1" \
    CORS_ALLOWED_ORIGINS="http://localhost:8000" \
    CSRF_TRUSTED_ORIGINS="http://localhost:8000" \
    python manage.py collectstatic --noinput

# Switch to non-root user
USER appuser

EXPOSE 8000

# Health check against Django health endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://127.0.0.1:8000/api/v1/health/ || exit 1

# Safe invocation with /bin/sh immune to Windows file permission loss
ENTRYPOINT ["/bin/sh", "/app/entrypoint.sh"]

# Default command starts Gunicorn WSGI server
CMD ["/bin/sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${GUNICORN_WORKERS:-3} --threads ${GUNICORN_THREADS:-4} --timeout ${GUNICORN_TIMEOUT:-60} --keep-alive ${GUNICORN_KEEPALIVE:-95} --access-logfile -"]
