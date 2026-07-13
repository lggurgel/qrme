from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    REDIS_URL=(str, "redis://redis:6379"),
    MAX_UPLOAD_MB=(int, 15),
    MAX_PDF_PAGES=(int, 10),
    RESULT_TTL_SECONDS=(int, 3600),
    UPLOAD_RATE_PER_MIN=(int, 10),
    UPLOAD_DIR=(str, "/uploads"),
)

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "rest_framework",
    "jobs",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": False,
        "OPTIONS": {"context_processors": []},
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": env.db("DATABASE_URL")}

# One Redis instance, separate logical DBs: 0=broker, 1=cache/throttle, 2=stats/presence
REDIS_URL = env("REDIS_URL")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"{REDIS_URL}/1",
    }
}
STATS_REDIS_URL = f"{REDIS_URL}/2"

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.JSONParser",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {"uploads": f"{env('UPLOAD_RATE_PER_MIN')}/min"},
    "EXCEPTION_HANDLER": "jobs.errors.api_exception_handler",
    "NUM_PROXIES": 1,
    "TEST_REQUEST_DEFAULT_FORMAT": "multipart",
}

# Upload / decode limits
MAX_UPLOAD_MB = env("MAX_UPLOAD_MB")
MAX_PDF_PAGES = env("MAX_PDF_PAGES")
RESULT_TTL_SECONDS = env("RESULT_TTL_SECONDS")
UPLOAD_DIR = env("UPLOAD_DIR")

# Celery
CELERY_BROKER_URL = f"{REDIS_URL}/0"
CELERY_TASK_IGNORE_RESULT = True  # job state lives in Postgres, not the result backend
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_SOFT_TIME_LIMIT = 60
CELERY_TASK_TIME_LIMIT = 90
CELERY_BEAT_SCHEDULE = {
    "flush-stats": {"task": "jobs.tasks.flush_stats", "schedule": 300},
    "purge-expired": {"task": "jobs.tasks.purge_expired", "schedule": 3600},
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
