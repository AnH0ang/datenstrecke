from importlib.metadata import version

from config.env import env

# Where errors go: those of the API and the workers, and those of the Studio in the browsers of people. Each one is off
# without a DSN, and then none of the code of Sentry is loaded. Whoever opens the Studio can read the second one.
SENTRY_DSN = env.str("SENTRY_DSN", default="")
SENTRY_STUDIO_DSN = env.str("SENTRY_STUDIO_DSN", default="")
SENTRY_ENVIRONMENT = env.str("SENTRY_ENVIRONMENT", default="") or (
    "development" if env.bool("DJANGO_DEBUG", default=False) else "production"
)
SENTRY_RELEASE = env.str("SENTRY_RELEASE", default="") or f"datenstrecke@{version('datenstrecke')}"
