from config.env import env

# Vite serves the files of the Studio in development. A release has them built, with the names in a manifest.
DJANGO_VITE = {
    "default": {
        "app_client_class": "datenstrecke.frontend.vite.SameOriginClient",
        "dev_mode": env.bool("DJANGO_DEBUG", default=False),
        "static_url_prefix": "studio",
    }
}
# Built files carry a hash in their name.
WHITENOISE_IMMUTABLE_FILE_TEST = r"^/static/studio/assets/"
