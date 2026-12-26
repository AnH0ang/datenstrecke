from pathlib import Path

from config.env import BASE_DIR, env

# Snapshots, logs and previews, as an fsspec URL. Only workers write here.
DATENSTRECKE_STORE = env.str("DATENSTRECKE_STORE", default=str(BASE_DIR / ".datenstrecke" / "store"))
# Bare repositories, and one read-only checkout per commit.
REPOS_DIR = Path(env.str("DATENSTRECKE_REPOS", default=str(BASE_DIR / ".datenstrecke" / "repos")))
# The only place that `local` connections and uploads may point to.
LOCAL_DATA_DIR = Path(env.str("DATENSTRECKE_DATA", default=str(BASE_DIR / ".datenstrecke" / "data")))
# Project environments, by lockfile hash.
ENVIRONMENTS_DIR = Path(env.str("DATENSTRECKE_ENVIRONMENTS", default=str(BASE_DIR / ".datenstrecke" / "envs")))
# Where a lockfile of a project finds the datenstrecke package.
PACKAGE_DIR = BASE_DIR

# Encrypts connection secrets. Falls back to the secret key.
SALT_KEY = env.list("DATENSTRECKE_ENCRYPTION_KEYS", default=["datenstrecke"])
