from config.env import env

TEMPORAL_ADDRESS = env.str("TEMPORAL_ADDRESS", default="localhost:7233")
WORKER_THREADS = env.int("DATENSTRECKE_WORKER_THREADS", default=4)

NOTEBOOK_SESSIONS = env.int("DATENSTRECKE_NOTEBOOK_SESSIONS", default=20)
"""How many notebook sessions a worker of the interactive pool serves at once."""
