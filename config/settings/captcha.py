from config.env import env

# Turnstile of Cloudflare shows that a person asks for an account, and not a program. Both keys come from its dashboard.
TURNSTILE_SITE_KEY = env.str("TURNSTILE_SITE_KEY", default="")
TURNSTILE_SECRET_KEY = env.str("TURNSTILE_SECRET_KEY", default="")
