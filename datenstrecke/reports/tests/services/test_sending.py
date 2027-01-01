"""When a report goes out by email, and to whom."""

import re

import pytest

from datenstrecke.access.models import AuditEntry
from datenstrecke.connections.services.channels import channel_set
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.reports.services import sending
from datenstrecke.runs.models import Alert, Run
from datenstrecke.runs.services import runs
from datenstrecke.runs.tests.utils import build

REPORT = """\
title: Sales
send_to: [team, boss]
items:
  - type: table
    title: By kind
    dataset: totals
    totals: [{column: amount}]
"""


def publish(text, file="reports/sales.yaml"):
    repositories.commit_write(folder_of("shop"), "main", {file: text}, "Write a report", "Olga", "owner@example.com")


@pytest.fixture
def report(shop, inline, monkeypatch):
    """A published report for two people. What Temporal would start is done at once."""
    for name in ("team", "boss"):
        channel_set(project=shop, name=name, kind="email", target=f"{name}@example.com", url="")

    def start(name, *args, **options):
        if name == "report":
            started.append(options["id"])
            try:
                sending.report_send(alert_id=args[0])
            except ApplicationError as error:
                failed.append(error.message)

    started, failed = [], []
    monkeypatch.setattr(temporal, "workflow_start", start)
    publish(REPORT)
    start.started, start.failed = started, failed
    return start


def prod(shop, owner, inline, **options):
    return build(shop, owner, inline, environment="prod", **options)


def addresses(mailoutbox):
    return [message.to for message in mailoutbox]


def test_a_report_goes_out_once_its_data_is_new(shop, owner, inline, report, mailoutbox, settings):
    settings.STUDIO_URL = "https://studio.example.com"
    prod(shop, owner, inline)
    assert addresses(mailoutbox) == [["boss@example.com"], ["team@example.com"]]
    message = mailoutbox[0]
    assert message.subject == "shop: Sales"
    link = "https://studio.example.com/projects/shop/reports/sales?env=prod"
    assert message.body.count(link) == 1
    [html] = message.alternatives
    assert (html.mimetype, link in html.content) == ("text/html", True)
    # The numbers of prod, with the total of both kinds.
    assert re.search(r"^Total +6$", message.body, re.MULTILINE)
    # Nobody waits for it any more, and the log knows who got what.
    assert not Alert.objects.exists()
    entries = AuditEntry.objects.filter(operation="report_send").order_by("target")
    assert [(entry.principal, entry.environment, entry.target) for entry in entries] == [
        ("owner@example.com", "prod", "sales to boss/totals"),
        ("owner@example.com", "prod", "sales to team/totals"),
    ]


def test_a_run_that_renews_nothing_of_it_sends_nothing(shop, owner, inline, report, mailoutbox):
    prod(shop, owner, inline)
    mailoutbox.clear()
    prod(shop, owner, inline)
    assert addresses(mailoutbox) == []
    # It writes the file again, which no report shows.
    prod(shop, owner, inline, targets=["out"], force=True)
    assert addresses(mailoutbox) == []
    prod(shop, owner, inline, targets=["totals"], force=True)
    assert len(mailoutbox) == 2


def test_a_branch_sends_nothing(shop, owner, inline, report, mailoutbox):
    repositories.commit_write(
        folder_of("shop"), "work", {"reports/sales.yaml": REPORT}, "Add", "Olga", "owner@example.com"
    )
    assert build(shop, owner, inline).status == "succeeded"
    assert addresses(mailoutbox) == []


def test_only_what_is_published_counts(shop, owner, inline, report, mailoutbox):
    publish(REPORT.replace("send_to: [team, boss]\n", ""))
    wider = REPORT.replace("[team, boss]", "[team]")
    repositories.commit_write(
        folder_of("shop"), "work", {"reports/sales.yaml": wider}, "Add", "Olga", "owner@example.com"
    )
    prod(shop, owner, inline)
    assert addresses(mailoutbox) == []


def test_a_snapshot_from_a_branch_is_new_in_prod(shop, owner, inline, report, mailoutbox):
    assert build(shop, owner, inline).status == "succeeded"
    run = prod(shop, owner, inline)
    assert run.nodes.get(node="sum_up").status == "reused"
    assert len(mailoutbox) == 2


def test_what_is_read_through_counts_by_what_it_reads(shop, owner, inline, report, mailoutbox):
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    flow = flow.replace("datasets:\n", "datasets:\n  sorted: {stored: false}\n")
    more = "  sort_up: {type: query, inputs: {data: totals}, outputs: {data: sorted}, ops: [{sort: [kind]}]}\n"
    publish(flow + more, "flows/main.yaml")
    publish(REPORT.replace("dataset: totals", "query: SELECT kind, amount FROM sorted"))
    prod(shop, owner, inline)
    assert len(mailoutbox) == 2


def test_a_column_with_the_name_of_a_dataset_sends_nothing(shop, owner, inline, report, mailoutbox):
    publish(REPORT.replace("dataset: totals", "query: SELECT amount, id AS totals FROM orders"))
    prod(shop, owner, inline)
    assert report.started
    assert addresses(mailoutbox) == []
    assert not Alert.objects.exists()


def test_data_that_came_only_halfway_is_not_sent(shop, owner, inline, report, mailoutbox):
    publish(REPORT + "  - {type: table, dataset: out}\n")
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    publish(
        flow.replace("path: out/totals.parquet\n", "path: out/totals.parquet\n    checks: [{row_count: {min: 9}}]\n"),
        "flows/main.yaml",
    )
    run = prod(shop, owner, inline)
    assert (run.status, run.nodes.get(node="sum_up").status) == ("failed", "built")
    assert addresses(mailoutbox) == []


def test_a_cancelled_run_sends_nothing(shop, owner, inline, report, mailoutbox, monkeypatch):
    finish = runs.run_finish
    monkeypatch.setattr(runs, "run_finish", lambda run_id, cancelled: finish(run_id=run_id, cancelled=True))
    assert prod(shop, owner, inline).status == Run.Status.CANCELLED
    assert addresses(mailoutbox) == []


def test_who_did_not_get_it_gets_it_with_the_next_run(shop, owner, inline, report, mailoutbox, monkeypatch):
    from datenstrecke.connections.channels.email import Email

    send = Email.send

    def refuse(self, *, target, url, message):
        if target == "team@example.com":
            raise OSError("The mail server is away")
        send(self, target=target, url=url, message=message)

    monkeypatch.setattr(Email, "send", refuse)
    run = prod(shop, owner, inline)
    # The run is fine, and the channel shows what is wrong.
    assert run.status == "succeeded"
    assert addresses(mailoutbox) == [["boss@example.com"]]
    assert shop.channels.get(name="team").send_error == "The mail server is away"
    assert report.failed == ["The report sales did not reach team"]
    monkeypatch.setattr(Email, "send", send)
    prod(shop, owner, inline)
    assert addresses(mailoutbox) == [["boss@example.com"], ["team@example.com"]]
    assert not Alert.objects.exists()
    # The same id, so that Temporal starts no second row of attempts while the first one goes on.
    assert len(report.started) == 2
    assert len({*report.started}) == 1
    prod(shop, owner, inline)
    assert len(mailoutbox) == 2


def test_new_data_takes_the_place_of_a_report_that_did_not_arrive(shop, owner, inline, report, mailoutbox, settings):
    mailers, settings.MAILERS = settings.MAILERS, {}
    prod(shop, owner, inline)
    assert shop.channels.get(name="boss").send_error.startswith("No mail server is set up.")
    old = Alert.objects.get()
    settings.MAILERS = mailers
    prod(shop, owner, inline, targets=["totals"], force=True)
    assert len(mailoutbox) == 2
    assert not Alert.objects.exists()
    # The attempts for the old one that are still to come find nothing to do.
    sending.report_send(alert_id=str(old.id))
    assert len(mailoutbox) == 2


def test_a_report_without_numbers_is_told_on_its_channels(shop, owner, inline, report, mailoutbox, monkeypatch):
    def offline(**values):
        raise ApplicationError("The interactive pool is offline", code="pool_offline")

    monkeypatch.setattr(sending, "report_run", offline)
    assert prod(shop, owner, inline).status == "succeeded"
    assert addresses(mailoutbox) == []
    assert shop.channels.get(name="team").send_error == (
        "The report sales has no numbers: The interactive pool is offline"
    )
    assert Alert.objects.get().told == []


def test_only_email_channels_get_a_report(shop, owner, inline, report, mailoutbox):
    channel_set(project=shop, name="boss", kind="slack", target="", url="https://hooks.example.com/T")
    prod(shop, owner, inline)
    assert addresses(mailoutbox) == [["team@example.com"]]
    assert shop.channels.get(name="boss").sent_at is None


def test_whatever_goes_wrong_the_run_is_fine(shop, owner, inline, report, monkeypatch):
    def broken(**values):
        raise RuntimeError("broken")

    monkeypatch.setattr(sending, "report_renewed", broken)
    assert prod(shop, owner, inline).status == "succeeded"


def test_it_says_what_is_too_old(shop, owner, inline, report, mailoutbox, monkeypatch):
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    publish(flow.replace("  totals:\n", "  totals:\n    max_age: 1h\n"), "flows/main.yaml")
    prod(shop, owner, inline)
    assert "too old" not in mailoutbox[0].body
    snapshot = shop.snapshots.get(node="totals", environment="prod")
    # The other dataset of the report is renewed, and this one is from last year.
    publish(REPORT + "  - {type: table, dataset: out}\n")
    type(snapshot).objects.filter(id=snapshot.id).update(built_at="2025-03-01T08:00:00Z")
    prod(shop, owner, inline, targets=["out"], force=True)
    assert "totals is too old: it was built on 2025-03-01 at 08:00 UTC, and may get 1h old" in mailoutbox[-1].body
