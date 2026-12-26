from config.env import env

MLFLOW_TRACKING_URI = env.str("MLFLOW_TRACKING_URI", default="http://localhost:5000")
