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
    WORKER_CONCURRENCY=(int, 4),
    SECURE_SSL_REDIRECT=(bool, False),
    SECURE_HSTS_SECONDS=(int, 0),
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
    # Rejects oversized requests by Content-Length before the body is read —
    # the edge cap nginx provides locally, for deploys with no proxy of our own.
    "jobs.middleware.MaxBodySizeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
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
STATIC_ROOT = BASE_DIR / "staticfiles"
# Served at the URL root: the service worker must live at / to get root scope,
# and the manifest sits next to it.
WHITENOISE_ROOT = BASE_DIR / "root_static"
WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Compressed but manifest-less: no collectstatic dependency in dev/tests.
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
WHITENOISE_USE_FINDERS = DEBUG  # serve straight from static/ in dev

# Behind a TLS-terminating proxy (Railway, nginx) trust X-Forwarded-Proto.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env("SECURE_SSL_REDIRECT")
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]  # platform healthchecks arrive over plain http
SECURE_HSTS_SECONDS = env("SECURE_HSTS_SECONDS")
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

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

# Celery
CELERY_BROKER_URL = f"{REDIS_URL}/0"
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_WORKER_CONCURRENCY = env("WORKER_CONCURRENCY")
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
