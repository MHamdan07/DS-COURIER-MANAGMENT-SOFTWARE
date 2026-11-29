from django.core.exceptions import ImproperlyConfigured
from .base import *  # noqa: F403

DEBUG = False

# Celery runs tasks eagerly during tests (no Redis required)
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Fast password hasher for test execution
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "momentum-test-cache",
    }
}

# Strict test database isolation (#26)
if not env.str("TEST_DATABASE_URL", default=""):
    raise ImproperlyConfigured("Missing required environment variable: TEST_DATABASE_URL")

DATABASES = {
    "default": env.db_url("TEST_DATABASE_URL")
}
DATABASES["default"]["ATOMIC_REQUESTS"] = True
DATABASES["default"]["CONN_MAX_AGE"] = 0
test_db_name = DATABASES["default"]["NAME"] or "test_momentum_dev"
DATABASES["default"]["TEST"] = {
    "NAME": test_db_name,
}

# Apply database schema if configured (e.g. DATABASE_SCHEMA=erp)
db_schema = env.str("DATABASE_SCHEMA", default="").strip()
if db_schema:
    existing_options = DATABASES["default"].setdefault("OPTIONS", {}).get("options", "")
    schema_option = f"-c search_path={db_schema},extensions,public"
    DATABASES["default"]["OPTIONS"]["options"] = f"{existing_options} {schema_option}".strip()

db_sslmode = env.str("DATABASE_SSLMODE", default="").strip()
if db_sslmode:
    DATABASES["default"].setdefault("OPTIONS", {})["sslmode"] = db_sslmode
