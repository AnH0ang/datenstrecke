from config.env import env

OIDC_SERVER_URL = env.str("OIDC_SERVER_URL", default="")
OIDC_GROUP_CLAIM = env.str("OIDC_GROUP_CLAIM", default="groups")
# For a provider that never sends `email_verified`, such as Microsoft Entra ID.
OIDC_EMAIL_VERIFIED = env.bool("OIDC_EMAIL_VERIFIED", default=False)

# For development and for an installation without an identity provider.
DATENSTRECKE_PASSWORD_SIGN_IN = env.bool("DATENSTRECKE_PASSWORD_SIGN_IN", default=False)
# Whether strangers can make an account. Members come in by an invitation either way.
DATENSTRECKE_SIGN_UP = env.bool("DATENSTRECKE_SIGN_UP", default=True)
# Whether they can also create projects. A project runs its code on the workers.
DATENSTRECKE_SIGN_UP_PROJECTS = env.bool("DATENSTRECKE_SIGN_UP_PROJECTS", default=True)
# The first person with instance:admin. Applied by `manage.py setup` and at sign-in.
DATENSTRECKE_ADMIN_EMAIL = env.str("DATENSTRECKE_ADMIN_EMAIL", default="")
DATENSTRECKE_ADMIN_PASSWORD = env.str("DATENSTRECKE_ADMIN_PASSWORD", default="")

# In seconds: how long the link in a mail works with which somebody chooses a new password, or makes an account.
PASSWORD_RESET_TIMEOUT = 60 * 60
SIGN_UP_TIMEOUT = 24 * 60 * 60

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
LOGIN_REDIRECT_URL = "/"
LOGIN_URL = "/sign-in"
ACCOUNT_ADAPTER = "datenstrecke.authentication.adapters.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "datenstrecke.authentication.adapters.SocialAccountAdapter"
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*"]
ACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_ONLY = False
SOCIALACCOUNT_LOGIN_ON_GET = False
# A verified address opens the account that was added by it.
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True

# The provider of the company. Only its groups count, and only its addresses can be vouched for.
OIDC_APP = {
    "provider_id": "oidc",
    "name": env.str("OIDC_NAME", default="Single sign-on"),
    "client_id": env.str("OIDC_CLIENT_ID", default=""),
    "secret": env.str("OIDC_CLIENT_SECRET", default=""),
    "settings": {"server_url": OIDC_SERVER_URL, "verified_email": OIDC_EMAIL_VERIFIED},
}
# Providers where anybody can have an account. Each one is on as soon as it has a client ID.
GOOGLE_APP = {
    "provider_id": "google",
    "name": "Google",
    "client_id": env.str("GOOGLE_CLIENT_ID", default=""),
    "secret": env.str("GOOGLE_CLIENT_SECRET", default=""),
    "settings": {"server_url": "https://accounts.google.com"},
}
GITLAB_APP = {
    "provider_id": "gitlab",
    "name": "GitLab",
    "client_id": env.str("GITLAB_CLIENT_ID", default=""),
    "secret": env.str("GITLAB_CLIENT_SECRET", default=""),
    "settings": {"server_url": "https://gitlab.com"},
}
GITHUB_APP = {
    "name": "GitHub",
    "client_id": env.str("GITHUB_CLIENT_ID", default=""),
    "secret": env.str("GITHUB_CLIENT_SECRET", default=""),
}
SOCIALACCOUNT_PROVIDERS = {
    "openid_connect": {
        "OAUTH_PKCE_ENABLED": True,
        "APPS": [
            *([OIDC_APP] if OIDC_SERVER_URL else []),
            *(app for app in (GOOGLE_APP, GITLAB_APP) if app["client_id"]),
        ],
    },
    # GitHub does not speak OpenID Connect.
    "github": {"OAUTH_PKCE_ENABLED": True, "APPS": [GITHUB_APP] if GITHUB_APP["client_id"] else []},
}
