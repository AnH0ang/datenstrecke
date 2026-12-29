import os

from config.env import env

# The usual variable of OpenTelemetry, which reads all of its others by itself. Without it, none of its code is loaded.
OPENTELEMETRY = bool(env.str("OTEL_EXPORTER_OTLP_ENDPOINT", default=""))
if OPENTELEMETRY:
    os.environ.setdefault("OTEL_SERVICE_NAME", "datenstrecke")
