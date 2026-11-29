"""
Production settings for Momentum Logistics ERP 2.0.
Used in Coolify / Docker container deployments behind reverse proxy.
"""
from .base import *  # noqa: F403
from .base import env

DEBUG = False

# Host, CORS, and CSRF origins from environment (comma-separated lists)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS")

# Reverse proxy SSL termination (Coolify / Traefik / Caddy / Nginx)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True

# HTTPS-only security cookies
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Do not force SSL redirect inside Django container (Coolify's reverse proxy handles HTTPS)
SECURE_SSL_REDIRECT = False

# Production logging to stdout/stderr (console only, no filesystem log files)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[%(asctime)s] %(levelname)s [%(name)s:%(lineno)s] %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "django.security": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "core": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "apps": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
