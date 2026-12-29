from config.env import env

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
# Without a mail server there is no mailer. Django would try the machine itself.
MAILERS = {"default": SMTP_SERVER} if SMTP_HOST else {}
# The host has only a port in development.
HOST_NAME = env.str("DATENSTRECKE_HOST", default="").partition(":")[0] or "localhost"
DEFAULT_FROM_EMAIL = env.str("SMTP_FROM", default="") or f"datenstrecke@{HOST_NAME}"
