import os

from config.env import env

MLFLOW_TRACKING_URI = env.str("MLFLOW_TRACKING_URI", default="http://localhost:5000")

# The server only asks MLflow for small things. When it is away, that should show in seconds, and not after the minutes
# that its client waits by default.
os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "3")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "10")
# MLflow sends usage data to its makers by default.
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
