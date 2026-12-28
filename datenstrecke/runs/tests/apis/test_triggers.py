from urllib.parse import urlsplit

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.runs.models import Run, TriggerWebhook
from datenstrecke.runs.services.triggers import trigger_pause
from datenstrecke.runs.tests.utils import manifest_add
from datenstrecke.users.tests.factories import UserFactory

MANIFEST = """\
params:
  region: {type: string, default: eu}
  days: {type: int, default: 7}
triggers:
  nightly: {cron: 0 5 * * *, build: [out]}
  upload: {webhook: true, build: [out], params: {days: 1}}
  new_orders: {watch: {datasets: [orders]}, build: [out]}
  report: {after: nightly, build: [out]}
"""


@pytest.fixture
def address(shop, owner, client_of, inline):
    """The path of the webhook of `upload`, with its secret."""
    cache.clear()
    manifest_add(MANIFEST)
    made = client_of(owner).post(reverse("api:runs:trigger-webhook-create", args=["shop", "upload"]))
    assert made.status_code == 200
    return urlsplit(made.json()["url"]).path


def test_each_kind_of_trigger_is_listed(shop, owner, client_of, address):
    found = client_of(owner).get(reverse("api:runs:trigger-list", args=["shop"])).json()["triggers"]
    nightly, upload, orders, report = found
    assert (nightly["cron"], nightly["watch"], nightly["after"], nightly["webhook"]) == ("0 5 * * *", None, "", False)
    assert (upload["webhook"], upload["webhook_address"]["created_by"]) == (True, "Olga")
    assert (orders["watch"]["datasets"], orders["watch"]["every"], orders["looked_at"]) == (["orders"], "10m", None)
    assert (report["after"], report["webhook_address"]) == ("nightly", None)


def test_a_call_starts_the_trigger_without_a_token(shop, address):
    answer = APIClient().post(address, {"params": {"region": "us"}, "zen": "Design for failure."}, format="json")
    assert answer.status_code == 200
    run = Run.objects.get()
    assert answer.json() == {"run": str(run.id)}
    assert (run.trigger, run.environment, run.created_by.label) == ("upload", "prod", "trigger")
    assert run.params == {"days": "1", "region": "us"}
    assert TriggerWebhook.objects.get().used_at
    entry = AuditEntry.objects.get(operation="trigger_webhook_call")
    assert (entry.principal, entry.target, entry.outcome) == ("shop+trigger", "upload", "allowed")


def test_a_call_needs_no_body(shop, address):
    assert APIClient().post(address).status_code == 200


def test_a_call_can_only_set_parameters_of_the_project(shop, address):
    answer = APIClient().post(address, {"params": {"targets": "all"}}, format="json")
    assert (answer.status_code, answer.json()["errors"][0]["detail"]) == (400, "Unknown parameter targets")
    answer = APIClient().post(address, {"params": {"days": "many"}}, format="json")
    assert (answer.status_code, answer.json()["errors"][0]["detail"]) == (400, "'many' is not a int")
    assert not Run.objects.exists()
    assert AuditEntry.objects.filter(operation="trigger_webhook_call", outcome="failed").count() == 2


def test_one_run_at_a_time_and_none_while_it_is_paused(shop, address):
    client = APIClient()
    assert client.post(address).status_code == 200
    assert client.post(address).json()["errors"][0]["code"] == "trigger_busy"
    Run.objects.update(status=Run.Status.SUCCEEDED)
    trigger_pause(project=shop, name="upload", paused=True)
    assert client.post(address).json()["errors"][0]["code"] == "trigger_paused"


def test_a_wrong_address_tells_nothing(shop, address):
    known = TriggerWebhook.objects.get()
    client = APIClient()
    unknown = client.post(
        reverse("api:runs:trigger-webhook-call", args=[shop.id, "x"]), "no json", content_type="text/plain"
    )
    wrong = client.post(
        reverse("api:runs:trigger-webhook-call", args=[known.id, "x"]), "no json", content_type="text/plain"
    )
    assert (unknown.status_code, unknown.json()) == (404, wrong.json())
    assert client.get(address).status_code == 405
    assert not Run.objects.exists()
    assert not AuditEntry.objects.filter(operation="trigger_webhook_call").exists()


def test_a_new_address_and_a_deleted_one_end_the_old_one(shop, owner, client_of, address):
    client = client_of(owner)
    made = client.post(reverse("api:runs:trigger-webhook-create", args=["shop", "upload"])).json()["url"]
    assert APIClient().post(address).status_code == 404
    assert client.post(reverse("api:runs:trigger-webhook-delete", args=["shop", "upload"])).json() == {"deleted": True}
    assert APIClient().post(urlsplit(made).path).status_code == 404


def test_the_secret_is_stored_as_a_hash_and_is_not_in_the_audit_log(shop, address):
    webhook, secret = TriggerWebhook.objects.get(), address.rsplit("/", 1)[-1]
    APIClient().post(address)
    assert len(secret) >= 43
    assert secret not in str(vars(webhook))
    assert not [entry for entry in AuditEntry.objects.all() if secret in str(vars(entry))]


def test_an_address_needs_the_scope_and_a_trigger_that_takes_calls(shop, owner, client_of, address):
    viewer = UserFactory()
    BindingFactory(user=viewer, project=shop, role_name="viewer")
    refused = client_of(viewer).post(reverse("api:runs:trigger-webhook-create", args=["shop", "upload"]))
    assert refused.json()["errors"][0]["detail"] == "Missing scope trigger:write"
    other = client_of(owner).post(reverse("api:runs:trigger-webhook-create", args=["shop", "nightly"]))
    assert other.json()["errors"][0]["code"] == "no_webhook"


def test_too_many_calls_are_refused(shop, address):
    client = APIClient()
    answers = [client.post(f"{address}x").status_code for _ in range(61)]
    assert (set(answers[:60]), answers[60]) == ({404}, 429)
