from config.env import env

SIGN_UP_ORGANIZATIONS = env.bool("DATENSTRECKE_SIGN_UP_ORGANIZATIONS", default=False)
"""Whether everybody who signs up gets an organisation of their own. Otherwise they come into the first one, which is
right for the server of a single company."""

LIMITS = env.dict("DATENSTRECKE_LIMITS", default={})
"""How much an organisation may use, unless it has limits of its own, such as `steps=2,memory_gb=4`."""
