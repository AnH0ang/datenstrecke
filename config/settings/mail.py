from config.env import env

# A provider that takes mail through an API, by the name of its module in Anymail: https://anymail.dev/en/stable/esps/
MAIL_PROVIDER = env.str("MAIL_PROVIDER", default="")
MAIL_API = {
    "BACKEND": f"anymail.backends.{MAIL_PROVIDER}.EmailBackend",
    # The settings of the provider there, without its name: `api_key` for RESEND_API_KEY.
    "OPTIONS": env.dict("MAIL_OPTIONS", default={}),
}
# Every other one, through its mail server.
SMTP_HOST = env.str("SMTP_HOST", default="")
SMTP_SECURITY = env.str("SMTP_SECURITY", default="starttls", choices=("starttls", "tls", "none"))
SMTP_SERVER = {
    "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "OPTIONS": {
        "host": SMTP_HOST,
        "port": env.int("SMTP_PORT", default=587),
        "username": env.str("SMTP_USER", default=""),
        "password": env.str("SMTP_PASSWORD", default=""),
        "use_tls": SMTP_SECURITY == "starttls",
        "use_ssl": SMTP_SECURITY == "tls",
        "timeout": 10,
    },
}
# Without either of them there is no mailer. Django would try the machine itself.
MAILERS = {"default": MAIL_API} if MAIL_PROVIDER else {"default": SMTP_SERVER} if SMTP_HOST else {}
ANYMAIL = {
    "REQUESTS_TIMEOUT": 10,
    # Whoever has a link from a mail can open an account with it. A provider that counts clicks leads it through a
    # server of its own, and may lose what is behind the #.
    "SEND_DEFAULTS": {"track_clicks": False, "track_opens": False},
    # Some have no such switch for a single mail, such as Resend. Anymail would refuse to send it then.
    "IGNORE_UNSUPPORTED_FEATURES": True,
}
# The host has only a port in development.
HOST_NAME = env.str("DATENSTRECKE_HOST", default="").partition(":")[0] or "localhost"
DEFAULT_FROM_EMAIL = env.str("MAIL_FROM", default="") or env.str("SMTP_FROM", default="") or f"datenstrecke@{HOST_NAME}"
