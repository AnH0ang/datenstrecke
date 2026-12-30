from config.env import env

# The project of PostHog that usage data and errors go to. Without its token, nobody is asked whether they agree, and
# nothing is sent. The prefix keeps a token in somebody's shell from turning it on.
POSTHOG_TOKEN = env.str("DATENSTRECKE_POSTHOG_TOKEN", default="")
POSTHOG_HOST = env.str("DATENSTRECKE_POSTHOG_HOST", default="").rstrip("/") or "https://eu.i.posthog.com"
