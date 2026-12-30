from config.env import env

# Whether to ask GitHub once a day for the newest release. Development runs what is in the checkout.
DATENSTRECKE_RELEASE_CHECK = env.bool("DATENSTRECKE_RELEASE_CHECK", default=not env.bool("DJANGO_DEBUG", default=False))
