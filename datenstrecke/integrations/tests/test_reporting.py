"""What Sentry gets. In a process of its own, because the SDK changes Django when it starts. Nothing is sent."""

import json
import subprocess
import sys

import pytest

SCRIPT = """
import io, json, logging, sys, uuid
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults

import django
django.setup()
import sentry_sdk, structlog
from django.core.wsgi import get_wsgi_application
from django.urls import reverse
from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.integrations.runtime import InfrastructureError
from datenstrecke.runs.apis.trigger_webhooks import TriggerWebhookCallApi

secret, name, address = sys.argv[1:]


def capture(envelope):
    if event := envelope.get_event():  # and not the count of what was left out
        print(json.dumps(event))


sentry_sdk.get_client().transport.capture_envelope = capture


def post(self, request, **values):
    password = secret
    raise RuntimeError("a bug in a view")


environ = {}
setup_testing_defaults(environ)
body = json.dumps({"name": name}).encode()
environ |= {
    "REQUEST_METHOD": "POST",
    "HTTP_HOST": "localhost",
    "PATH_INFO": reverse("api:runs:trigger-webhook-call", args=[uuid.UUID(int=0), secret]),
    "QUERY_STRING": f"name={name}",
    "HTTP_COOKIE": f"sessionid={secret}",
    "REMOTE_ADDR": address,
    "CONTENT_TYPE": "application/json",
    "CONTENT_LENGTH": str(len(body)),
    "wsgi.input": io.BytesIO(body),
}
with patch.object(TriggerWebhookCallApi, "post", post):
    get_wsgi_application()(environ, lambda status, headers, error=None: None).close()

structlog.get_logger("datenstrecke.test").warning("a warning")
structlog.get_logger("datenstrecke.test").error("reports were not sent", project="shop")
for error in (NotFoundError(name), InfrastructureError(name), KeyError("a bug in a step")):
    try:
        raise error
    except Exception:
        logging.getLogger("temporalio.activity").warning("failed", exc_info=True, extra={"temporal_activity": "plan"})
"""


def environment(**given: str) -> dict[str, str]:
    return {
        "DJANGO_SETTINGS_MODULE": "config.django.base",
        "DJANGO_SECRET_KEY": "x",
        "DATENSTRECKE_HOST": "localhost",
        "SENTRY_DSN": "",
        **given,
    }


def test_errors_go_out_once_and_without_what_people_sent():
    private = ["hunter2", "nina@example.com", "203.0.113.9"]
    values = environment(SENTRY_DSN="https://key@sentry.test/1", SENTRY_ENVIRONMENT="demo")
    done = subprocess.run(
        [sys.executable, "-c", SCRIPT, *private], env=values, capture_output=True, text=True, check=True
    )
    view, line, step = map(json.loads, done.stdout.splitlines())
    assert view["exception"]["values"][-1]["value"] == "a bug in a view"
    assert view["request"] == {
        "method": "POST",
        "url": "http://localhost/api/v1/webhooks/00000000-0000-0000-0000-000000000000/…",
    }
    assert view["environment"] == "demo"
    assert view["release"].startswith("datenstrecke@")
    assert line["message"] == "reports were not sent"
    assert line["contexts"]["log"]["project"] == "shop"
    assert step["exception"]["values"][-1]["type"] == "KeyError"
    assert step["contexts"]["log"]["temporal_activity"] == "plan"
    assert not [text for text in private if text in done.stdout]


@pytest.mark.parametrize(("dsn", "loaded"), [("", False), ("https://key@sentry.test/1", True)])
def test_without_a_dsn_nothing_of_it_is_loaded(dsn, loaded):
    code = """
import sys, django
django.setup()
from django.core.wsgi import get_wsgi_application
get_wsgi_application()
import structlog
structlog.get_logger("x").info("a line")
print("sentry_sdk" in sys.modules)
"""
    done = subprocess.run(
        [sys.executable, "-c", code], env=environment(SENTRY_DSN=dsn), capture_output=True, text=True, check=True
    )
    assert done.stdout.splitlines()[-1] == str(loaded)
