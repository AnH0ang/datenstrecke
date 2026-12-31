from config.env import env

SANDBOX = env.str("DATENSTRECKE_SANDBOX", default="off")
"""Whether the code of projects runs in a jail: `on`, `off`, or `auto` for wherever the machine allows it."""

ALLOW_PRIVATE_NETWORKS = env.bool("DATENSTRECKE_ALLOW_PRIVATE_NETWORKS", default=True)
"""Whether projects may reach private addresses, such as a database of the company. The services of the installation and
the metadata of the cloud are closed to them either way."""

REACHABLE_NETWORKS = env.list("DATENSTRECKE_REACHABLE_NETWORKS", default=[])
"""Networks that projects may reach although a rule would forbid it, such as `10.1.2.0/24`."""
