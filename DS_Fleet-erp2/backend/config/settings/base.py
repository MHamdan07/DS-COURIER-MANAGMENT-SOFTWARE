from pathlib import Path
import environ
from django.core.exceptions import ImproperlyConfigured
from corsheaders.defaults import default_headers

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    SUPABASE_JWT_SECRET=(str, None),
)

# Read .env file if it exists (and .env.test if present)
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(env_file)
test_env_file = BASE_DIR / ".env.test"
if test_env_file.exists():
    environ.Env.read_env(test_env_file)

# Required environment variables — the application refuses to start if any are missing
REQUIRED_ENV_VARS = [
    "DJANGO_SECRET_KEY",
    "DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_SERVICE_ROLE_KEY",
    "APP_BASE_URL",
    "DJANGO_ALLOWED_HOSTS",
    "CORS_ALLOWED_ORIGINS",
    "CSRF_TRUSTED_ORIGINS",
]

missing_vars = [var for var in REQUIRED_ENV_VARS if not env.str(var, default="")]
if missing_vars:
    if len(missing_vars) == 1:
        raise ImproperlyConfigured(f"Missing required environment variable: {missing_vars[0]}")
    raise ImproperlyConfigured(
        f"Missing required environment variable: {missing_vars[0]} "
        f"(and {len(missing_vars) - 1} other missing: {', '.join(missing_vars[1:])})"
    )

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS")

# Supabase Auth configuration
SUPABASE_URL = env("SUPABASE_URL")
SUPABASE_JWT_SECRET = env("SUPABASE_JWT_SECRET", default=None)
SUPABASE_SERVICE_ROLE_KEY = env("SUPABASE_SERVICE_ROLE_KEY")
APP_BASE_URL = env("APP_BASE_URL")

# External Ingest & Bridge Keys (Optional — integrations stay disabled if unconfigured)
TRACKER_INGEST_KEY = env.str("TRACKER_INGEST_KEY", default="")
FUEL_INGEST_KEY = env.str("FUEL_INGEST_KEY", default="")
ORACLE_BRIDGE_KEY = env.str("ORACLE_BRIDGE_KEY", default="")

# Courier SMS / WhatsApp Gateway (Optional — logs locally when unconfigured)
SMS_GATEWAY_URL = env.str("SMS_GATEWAY_URL", default="")
SMS_GATEWAY_API_KEY = env.str("SMS_GATEWAY_API_KEY", default="")

# Feature Switches
CRM_ENABLED = env.bool("CRM_ENABLED", default=False)
COURIER_MODULE_ENABLED = env.bool("COURIER_MODULE_ENABLED", default=True)
FLEET_TRUCKING_MODULE_ENABLED = env.bool("FLEET_TRUCKING_MODULE_ENABLED", default=False)
WORKSHOP_MAINTENANCE_ENABLED = env.bool("WORKSHOP_MAINTENANCE_ENABLED", default=False)

# Application definition
INSTALLED_APPS = [
    # Django default apps
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Third party apps
    "rest_framework",
    "drf_spectacular",
    "corsheaders",

    # Local apps
    "core",
    "apps.platform",
    "apps.masterdata",
    "apps.operations",
    "apps.tracking",
    "apps.maintenance",
    "apps.costs",
    "apps.billing",
    "apps.finance",
    "apps.analytics",
    "apps.crm",
    "apps.digest",
    "apps.courier",
    "apps.merchants",
    "apps.hub_ops",
    "apps.lastmile",
    "apps.cod",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.SetAppUserIdMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database connection
DATABASES = {
    "default": env.db_url("DATABASE_URL")
}
DATABASES["default"]["ATOMIC_REQUESTS"] = True
DATABASES["default"]["CONN_MAX_AGE"] = 0

# Database schema: optional dedicated schema (e.g. "erp") for production
db_schema = env.str("DATABASE_SCHEMA", default="").strip()
if db_schema:
    existing_options = DATABASES["default"].setdefault("OPTIONS", {}).get("options", "")
    schema_option = f"-c search_path={db_schema},extensions,public"
    DATABASES["default"]["OPTIONS"]["options"] = f"{existing_options} {schema_option}".strip()

# Database SSL mode: optional override via DATABASE_SSLMODE (e.g. disable/prefer/require)
db_sslmode = env.str("DATABASE_SSLMODE", default="").strip()
if db_sslmode:
    DATABASES["default"].setdefault("OPTIONS", {})["sslmode"] = db_sslmode

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization & Timestamps
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Karachi"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
WHITENOISE_MANIFEST_STRICT = False

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.auth.SupabaseJWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",  # for browsable api / admin
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "core.exceptions.custom_exception_handler",
}

# OpenAPI documentation with drf-spectacular
SPECTACULAR_SETTINGS = {
    "TITLE": "Momentum Logistics ERP 2.0 API",
    "DESCRIPTION": "Modular monolith logistics and ERP API with Supabase Auth integration.",
    "VERSION": "2.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "UserStatusEnum": "apps.platform.models.identity.USER_STATUS_CHOICES",
        "ApprovalRequestStatusEnum": "apps.platform.models.governance.APPROVAL_REQUEST_STATUS_CHOICES",
        "StandardStatusEnum": "apps.platform.models.organization.STANDARD_STATUS_CHOICES",
    },
}

# Integration Configurations Directory
INTEGRATION_CONFIG_DIR = Path(
    env("INTEGRATION_CONFIG_DIR", default=str(BASE_DIR / "integration_configs"))
)

# Caching Configuration (Optional Redis; falls back to local memory if missing)
REDIS_URL = env.str("REDIS_URL", default="").strip() or None
if REDIS_URL and not REDIS_URL.startswith("dummy") and "<" not in REDIS_URL and "UPSTASH" not in REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
    CELERY_BROKER_URL = REDIS_URL
    CELERY_RESULT_BACKEND = REDIS_URL
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "momentum-dev-cache",
        }
    }
    CELERY_BROKER_URL = "memory://"
    CELERY_RESULT_BACKEND = "cache+memory://"
    CELERY_TASK_ALWAYS_EAGER = True
CELERY_TIMEZONE = "Asia/Karachi"
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60

from celery.schedules import crontab

CELERY_BEAT_SCHEDULE = {
    # Operations
    "detect_delays": {
        "task": "apps.operations.tasks.detect_delays_task",
        "schedule": crontab(minute="*/10"),
    },
    # Tracking
    "run_tracking_checks": {
        "task": "apps.tracking.tasks.run_tracking_checks_task",
        "schedule": crontab(minute="*/5"),
    },
    # Masterdata / Documents
    "refresh_document_status": {
        "task": "apps.masterdata.tasks.refresh_document_status_task",
        "schedule": crontab(minute=15, hour=0),
    },
    "check_expiring_documents": {
        "task": "apps.masterdata.tasks.check_expiring_documents_task",
        "schedule": crontab(minute=0, hour=8),
    },
    # Maintenance
    "refresh_maintenance_schedules": {
        "task": "apps.maintenance.tasks.refresh_maintenance_schedules_task",
        "schedule": crontab(minute=30, hour=0),
    },
    # Finance
    "reset_stuck_postings": {
        "task": "apps.finance.tasks.reset_stuck_postings_task",
        "schedule": crontab(minute=0, hour="*"),
    },
    # Analytics
    "nightly_analytics_refresh": {
        "task": "apps.analytics.tasks.nightly_analytics_refresh",
        "schedule": crontab(minute=0, hour=1),
    },
    # Integration Connectors (Poll/Push)
    "poll_tracker_telemetry_all": {
        "task": "apps.tracking.tasks.poll_tracker_telemetry_task",
        "schedule": crontab(minute="*/5"),
    },
    "poll_fuel_readings_all": {
        "task": "apps.costs.tasks.poll_fuel_readings_task",
        "schedule": crontab(minute="*/10"),
    },
    "push_oracle_postings_all": {
        "task": "apps.finance.tasks.push_oracle_postings_task",
        "schedule": crontab(minute="*/15"),
    },
    # Daily Digest
    "digest_tick": {
        "task": "apps.digest.tasks.digest_tick",
        "schedule": crontab(minute="*/15"),
    },
}

# Max payload size for incoming integrations (allow up to 10MB in memory)
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

