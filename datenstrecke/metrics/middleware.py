import os
import time
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse, HttpResponseNotFound
from django.http.response import HttpResponseBase
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
from prometheus_client.multiprocess import MultiProcessCollector

from datenstrecke.metrics.collector import StateCollector
from datenstrecke.metrics.requests import COUNTED, DURATIONS, REQUESTS

ADDRESS = "/metrics"


class MetricsMiddleware:
    """Counts the requests, and answers Prometheus.

    It comes first and answers by itself, because Prometheus reaches the API under a name that Django does not serve,
    such as `api`. There is no sign-in, so only what asks the API directly gets an answer. The proxy keeps this address
    from the outside, and what a proxy passes on is refused here as well: after an update, one can still run with its
    old configuration.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        if request.path == ADDRESS:
            if "X-Forwarded-For" in request.headers:
                return HttpResponseNotFound()
            return HttpResponse(metrics_render(), content_type=CONTENT_TYPE_LATEST)
        begun = time.perf_counter()
        response = self.get_response(request)
        found = request.resolver_match
        operation = found.url_name.replace("-", "_") if found and found.url_name else "other"
        DURATIONS.labels(operation).observe(time.perf_counter() - begun)
        REQUESTS.labels(operation, response.status_code).inc()
        return response


def metrics_render() -> bytes:
    state = CollectorRegistry()
    state.register(StateCollector())
    counted = COUNTED
    if "PROMETHEUS_MULTIPROC_DIR" in os.environ:
        counted = CollectorRegistry()
        MultiProcessCollector(counted)
    return generate_latest(state) + generate_latest(counted)
