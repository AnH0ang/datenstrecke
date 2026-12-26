from config.env import env

OIDC_SERVER_URL = env.str("OIDC_SERVER_URL", default="")
OIDC_GROUP_CLAIM = env.str("OIDC_GROUP_CLAIM", default="groups")
# For a provider that never sends `email_verified`, such as Microsoft Entra ID.
OIDC_EMAIL_VERIFIED = env.bool("OIDC_EMAIL_VERIFIED", default=False)

# For development and for an installation without an identity provider.
DATENSTRECKE_PASSWORD_SIGN_IN = env.bool("DATENSTRECKE_PASSWORD_SIGN_IN", default=False)
# The first person with instance:admin. Applied by `manage.py setup` and at sign-in.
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
# A verified address opens the account that was added by it.
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_PROVIDERS = {
    "openid_connect": {
        "OAUTH_PKCE_ENABLED": True,
        "VERIFIED_EMAIL": OIDC_EMAIL_VERIFIED,
        "APPS": [
            {
                "provider_id": "oidc",
                "name": env.str("OIDC_NAME", default="Single sign-on"),
                "client_id": env.str("OIDC_CLIENT_ID", default=""),
                "secret": env.str("OIDC_CLIENT_SECRET", default=""),
                "settings": {"server_url": OIDC_SERVER_URL},
            }
        ]
        if OIDC_SERVER_URL
        else [],
    }
}
