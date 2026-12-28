import os
import tempfile
from pathlib import Path

os.environ["DJANGO_DEBUG"] = "on"

from config.django.base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test"
SALT_KEY = "test"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
DATENSTRECKE_PASSWORD_SIGN_IN = True
# Whatever the `.env` of the checkout says. The fixture `providers` configures them.
SOCIALACCOUNT_PROVIDERS = {"openid_connect": {"APPS": []}, "github": {"APPS": []}}
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False

ROOT = Path(tempfile.mkdtemp(prefix="datenstrecke-test-"))
DATENSTRECKE_STORE = str(ROOT / "store")
REPOS_DIR = ROOT / "repos"
LOCAL_DATA_DIR = ROOT / "data"
ENVIRONMENTS_DIR = ROOT / "environments"
