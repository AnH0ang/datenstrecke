import os
import tempfile
from pathlib import Path

os.environ["DJANGO_DEBUG"] = "on"
os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = ""  # no trace leaves a test
os.environ["SENTRY_DSN"] = os.environ["SENTRY_STUDIO_DSN"] = ""  # and no error
# The pytest workers share the processor. With a thread per core in each of them, they wait for each other.
os.environ.update(POLARS_MAX_THREADS="1", OMP_NUM_THREADS="1")

from config.django.base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test"
SALT_KEY = "test"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
STUDIO_URL = "https://studio.test"
DATENSTRECKE_PASSWORD_SIGN_IN = DATENSTRECKE_SIGN_UP = DATENSTRECKE_SIGN_UP_PROJECTS = True
DATENSTRECKE_RELEASE_CHECK = True
POSTHOG_TOKEN = ""  # no usage data leaves a test
# Whatever the `.env` of the checkout says. The fixture `providers` configures them.
SOCIALACCOUNT_PROVIDERS = {"openid_connect": {"APPS": []}, "github": {"APPS": []}}
ASSISTANT_PROVIDER = TURNSTILE_SITE_KEY = TURNSTILE_SECRET_KEY = ""
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
# Tests start servers on this machine, where no project may go otherwise.
REACHABLE_NETWORKS = ["127.0.0.0/8", "::1"]
# Tests never send mail: Django replaces the backend of every mailer that is there.
MAILERS = {"default": {}}

ROOT = Path(tempfile.mkdtemp(prefix="datenstrecke-test-"))
DATENSTRECKE_STORE = str(ROOT / "store")
REPOS_DIR = ROOT / "repos"
LOCAL_DATA_DIR = ROOT / "data"
ENVIRONMENTS_DIR = ROOT / "environments"
