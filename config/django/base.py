from config.env import BASE_DIR, env
from config.settings.tracing import OPENTELEMETRY

DEBUG = env.bool("DJANGO_DEBUG", default=False)
SECRET_KEY = env.str("DJANGO_SECRET_KEY", default="only-for-development" if DEBUG else env.NOTSET)
HOST = env.str("DATENSTRECKE_HOST", default="")
# In development Django accepts every .localhost name when the list is empty.
ALLOWED_HOSTS = [HOST, "localhost"] if HOST and not HOST.startswith(":") else []
if ALLOWED_HOSTS and (notebooks := env.str("DATENSTRECKE_NOTEBOOK_HOST", default="")):
    # The proxy asks at the name of a notebook whether somebody may open it.
    ALLOWED_HOSTS.append(f".{notebooks.partition(':')[0]}")
# Where people reach the Studio, for links in messages. It never comes from a request, whose host anybody can choose.
# Development does not know its own name, so there it is empty.
STUDIO_URL = env.str("DATENSTRECKE_STUDIO_URL", default="").rstrip("/") or (f"https://{HOST}" if ALLOWED_HOSTS else "")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.github",
    "allauth.socialaccount.providers.openid_connect",
    "anymail",
    "rest_framework",
    "drf_spectacular",
    "drf_standardized_errors",
    "django_filters",
    "django_vite",
    "datenstrecke.api",
    "datenstrecke.common",
    "datenstrecke.integrations",
    "datenstrecke.users",
    "datenstrecke.authentication",
    "datenstrecke.access",
    "datenstrecke.organizations",
    "datenstrecke.projects",
    "datenstrecke.connections",
    "datenstrecke.flows",
    "datenstrecke.runs",
    "datenstrecke.reports",
    "datenstrecke.registry",
    "datenstrecke.notebooks",
    "datenstrecke.packages",
    "datenstrecke.assistant",
    "datenstrecke.releases",
    "datenstrecke.frontend",
]

MIDDLEWARE = [
    "datenstrecke.metrics.middleware.MetricsMiddleware",
    *(["datenstrecke.integrations.telemetry.RequestTracing"] if OPENTELEMETRY else []),
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

DATABASES = {"default": env.db("DATABASE_URL", default="postgres://postgres:postgres@localhost:5432/datenstrecke")}
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DATABASES["default"]["OPTIONS"] = {
    "pool": {"min_size": 1, "max_size": env.int("DATABASE_POOL_SIZE", default=16), "timeout": 10}
}

AUTH_USER_MODEL = "users.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in ("UserAttributeSimilarityValidator", "MinimumLengthValidator", "CommonPasswordValidator")
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Only the limits on tries use it, in each process of the API. The default size of 300 entries is so small that somebody
# with a second address could push the count of the first one out.
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "OPTIONS": {"MAX_ENTRIES": 100_000}},
}

LANGUAGE_CODE = "en"
# The Studio has the same ones, in `shared/i18n/language.ts`. The cookie that it sets counts before the browser.
LANGUAGES = [("en", "English"), ("de", "Deutsch"), ("es", "Español"), ("vi", "Tiếng Việt")]
LOCALE_PATHS = [BASE_DIR / "datenstrecke" / "locale"]
TIME_ZONE = "UTC"
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "static"

# TLS ends at Caddy, or at portless in development. Caddy keeps the header only from trusted proxies.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = env.bool("DATENSTRECKE_SECURE_COOKIES", default=not DEBUG)
X_FRAME_OPTIONS = "SAMEORIGIN"

DATA_UPLOAD_MAX_MEMORY_SIZE = 50 * 1024 * 1024

from config.settings.assistant import *  # noqa: E402, F403
from config.settings.captcha import *  # noqa: E402, F403
from config.settings.frontend import *  # noqa: E402, F403
from config.settings.legal import *  # noqa: E402, F403
from config.settings.logging import *  # noqa: E402, F403
from config.settings.mail import *  # noqa: E402, F403
from config.settings.mlflow import *  # noqa: E402, F403
from config.settings.notebooks import *  # noqa: E402, F403
from config.settings.oidc import *  # noqa: E402, F403
from config.settings.organizations import *  # noqa: E402, F403
from config.settings.posthog import *  # noqa: E402, F403
from config.settings.releases import *  # noqa: E402, F403
from config.settings.rest import *  # noqa: E402, F403
from config.settings.sandbox import *  # noqa: E402, F403
from config.settings.sentry import *  # noqa: E402, F403
from config.settings.store import *  # noqa: E402, F403
from config.settings.temporal import *  # noqa: E402, F403
