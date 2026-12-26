from config.env import env

OIDC_SERVER_URL = env.str("OIDC_SERVER_URL", default="")
OIDC_GROUP_CLAIM = env.str("OIDC_GROUP_CLAIM", default="groups")

# For development and for an installation without an identity provider.
DATENSTRECKE_PASSWORD_SIGN_IN = env.bool("DATENSTRECKE_PASSWORD_SIGN_IN", default=False)
# With passwords and no provider, people sign up by themselves. An empty list lets every address in.
DATENSTRECKE_SIGN_UP_DOMAINS = env.list("DATENSTRECKE_SIGN_UP_DOMAINS", default=[])
# The first person with instance:admin. `manage.py setup` makes the account if there is a password,
# and a provider that has verified the address makes it one at sign-in.
DATENSTRECKE_ADMIN_EMAIL = env.str("DATENSTRECKE_ADMIN_EMAIL", default="")
DATENSTRECKE_ADMIN_PASSWORD = env.str("DATENSTRECKE_ADMIN_PASSWORD", default="")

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
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_PROVIDERS = {
    "openid_connect": {
        "OAUTH_PKCE_ENABLED": True,
        "APPS": [
            {
                "provider_id": "oidc",
                "name": env.str("OIDC_NAME", default="Single sign-on"),
                "client_id": env.str("OIDC_CLIENT_ID", default=""),
                "secret": env.str("OIDC_CLIENT_SECRET", default=""),
                "settings": {
                    "server_url": OIDC_SERVER_URL,
                    "verified_email": env.bool("OIDC_EMAIL_VERIFIED", default=False),
                    # Somebody who was added by address signs in to that account, if the address is verified.
                    "email_authentication": True,
                },
            }
        ]
        if OIDC_SERVER_URL
        else [],
    }
}
