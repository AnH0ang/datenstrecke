from config.env import env

# Where the imprint and the privacy policy of whoever runs the installation are. The Studio links to each one that is
# set, on the pages without a sign-in and in the help menu.
DATENSTRECKE_IMPRINT_URL = env.str("DATENSTRECKE_IMPRINT_URL", default="")
DATENSTRECKE_PRIVACY_URL = env.str("DATENSTRECKE_PRIVACY_URL", default="")
