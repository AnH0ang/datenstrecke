from config.env import env

TEMPORAL_ADDRESS = env.str("TEMPORAL_ADDRESS", default="localhost:7233")
WORKER_THREADS = env.int("DATENSTRECKE_WORKER_THREADS", default=4)
