"""How many requests the API has answered, and how long that took.

Each process of the server counts for itself. With `PROMETHEUS_MULTIPROC_DIR`, they write into files of that folder,
and an answer adds them up. Without it there has to be one process, as in development.
"""

import os
from pathlib import Path

if folder := os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
    # The library wants the folder to be there when it is imported.
    Path(folder).mkdir(parents=True, exist_ok=True)

from prometheus_client import CollectorRegistry, Counter, Histogram

COUNTED = CollectorRegistry()

REQUESTS = Counter(
    "datenstrecke_http_requests",
    "Requests by operation, as the audit log and the API schema call it",
    ["operation", "status"],
    registry=COUNTED,
)
DURATIONS = Histogram(
    "datenstrecke_http_request_duration_seconds",
    "Seconds until the answer to a request began",
    ["operation"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120],
    registry=COUNTED,
)
