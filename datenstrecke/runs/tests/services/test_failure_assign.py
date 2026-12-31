"""Somebody looks after a build that goes on failing in `prod`, until it works again."""

import pytest
from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import mail
from datenstrecke.projects import repositories
from datenstrecke.runs.models import Alert, NodeExecution, Run
from datenstrecke.runs.selectors.inbox import inbox_list
from datenstrecke.runs.selectors.runs import run_get_detail
from datenstrecke.runs.services import runs
from datenstrecke.runs.services.alerts import failure_assign, failure_settle
from datenstrecke.runs.tests.factories import NodeExecutionFactory, RunFactory
from datenstrecke.runs.tests.utils import edit
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def pat(shop):
    person = UserFactory(first_name="Pat", email="pat@example.com")
    BindingFactory(user=person, project=shop, role_name="operator")
    return person


@pytest.fixture
def end(shop):
    """A run in `prod` that has ended, as a failure when it gets an error."""

    def call(error="", *, target="out", environment="prod"):
        commit = repositories.commit_get(shop.folder, "main").id
        values = {"targets": [target], "commit": commit, "environment": environment}
        run = RunFactory(project=shop, status=Run.Status.RUNNING, **values)
        if error:
            NodeExecutionFactory(run=run, node="sum_up", status=NodeExecution.Status.FAILED, error=error)
        runs.run_finish(run_id=str(run.id), cancelled=False)
        run.refresh_from_db()
        return run

    return call


def failures(user) -> list[tuple[str, str, bool]]:
    return [(str(item.run.id)[-4:], item.assignee, item.mine) for item in inbox_list(user=user) if item.run]


def short(run) -> str:
    return str(run.id)[-4:]


def test_it_stays_with_the_person_until_the_build_works(shop, owner, pat, end):
    first = end("no column kind")
    assert failures(pat) == [(short(first), "", False)]
    failure_assign(run=first, assignee=pat.id, actor=owner)
    assert failures(pat) == [(short(first), "Pat", True)]
    assert failures(owner) == [(short(first), "Pat", False)]
    # The next one fails in another way, which is another alert.
    second = end("checks failed: totals 0:unique")
    assert failures(pat) == [(short(second), "Pat", True)]
    detail = run_get_detail(project=shop, environment="prod", run=str(first.id), user=owner)
    assert detail.problem.assignee == pat
    # Another build that works is no reason to forget it.
    end(target="totals")
    assert failures(pat) == [(short(second), "Pat", True)]
    assert failures(owner) == []
    end()
    assert failures(pat) == []
    assert run_get_detail(project=shop, environment="prod", run=str(second.id), user=owner).problem is None
    with pytest.raises(ApplicationError, match="does not fail in prod any more"):
        failure_assign(run=second, assignee=pat.id, actor=owner)


def test_nobody_has_to_have_it(shop, owner, pat, end):
    run = end("no column kind")
    failure_assign(run=run, assignee=pat.id, actor=pat)
    failure_assign(run=run, assignee=None, actor=owner)
    assert failures(pat) == [(short(run), "", False)]
    failure_settle(run=run)
    assert not Alert.objects.exists()
    assert failures(owner) == failures(pat) == []
    # The next one that fails is new.
    again = end("no column kind")
    assert failures(owner) == [(short(again), "", False)]


def test_what_fails_on_a_branch_is_nobodys_business(owner, end):
    with pytest.raises(ApplicationError, match="does not fail in prod"):
        failure_assign(run=end("oops", environment="work"), assignee=owner.id, actor=owner)


def test_only_somebody_who_sees_the_run_gets_it(shop, owner, end):
    stranger, dev = UserFactory(), UserFactory()
    BindingFactory(user=dev, project=shop, role_name="developer", environments="dev")
    run = end("oops")
    for person in (stranger, dev):
        with pytest.raises(ApplicationError, match="who may see the runs of prod"):
            failure_assign(run=run, assignee=person.id, actor=owner)


def test_a_mail_goes_to_the_new_one_only(owner, pat, end, monkeypatch, django_capture_on_commit_callbacks):
    sent = []
    monkeypatch.setattr(mail, "mail_ready", lambda: True)
    monkeypatch.setattr(mail, "mail_later", lambda write, **values: sent.append((values["to"], values["link"])))
    run = end("oops")
    with django_capture_on_commit_callbacks(execute=True):
        failure_assign(run=run, assignee=pat.id, actor=owner)
        failure_assign(run=run, assignee=pat.id, actor=owner)
        failure_assign(run=run, assignee=owner.id, actor=owner)
    assert sent == [("pat@example.com", f"https://studio.test/projects/shop/runs/{run.id}?env=prod")]


def test_through_the_api(shop, owner, pat, end, client_of):
    run, client = end("oops"), client_of(owner)

    def address(name):
        return reverse(f"api:runs:{name}", args=["shop", run.id], query={"env": "prod"})

    people = client.get(reverse("api:access:colleague-list", args=["shop"])).json()["people"]
    assert [(item["name"], item["can_publish"]) for item in people] == [("Olga", True), ("Pat", True)]
    assert client.get(address("run-get")).json()["problem"] == {"assignee_id": None, "assignee": ""}
    answer = client.post(address("run-assign"), {"assignee": str(pat.id)}, format="json").json()
    assert answer == {"assignee_id": str(pat.id), "assignee": "Pat"}
    [item] = client.get(reverse("api:runs:inbox-list")).json()["items"]
    assert (item["kind"], item["assignee"], item["mine"], item["run"]) == ("run", "Pat", False, str(run.id))
    assert client.post(address("run-settle")).json() == {"settled": True}
    assert client.get(address("run-get")).json()["problem"] is None


def test_reviews_through_the_api(shop, owner, pat, client_of):
    edit(shop, owner, "SUM(amount)", "MAX(amount)")

    def post(user, name, **body):
        answer = client_of(user).post(reverse(f"api:projects:{name}", args=["shop"]), body, format="json")
        assert answer.status_code == 200, answer.json()

    def change():
        return client_of(owner).get(reverse("api:projects:change-get", args=["shop"], query={"branch": "work"})).json()

    post(owner, "review-ask", branch="work", reviewers=[str(pat.id)], message="Look")
    [item] = client_of(pat).get(reverse("api:runs:inbox-list")).json()["items"]
    assert (item["kind"], item["environment"], item["run"], item["person"]) == ("review", "work", None, "Olga")
    post(pat, "review-refuse", branch="work", commit=change()["head"], comment="No")
    [request] = change()["review"]["requests"]
    assert (request["reviewer"], request["answer"], request["comment"], request["current"]) == (
        "Pat",
        "changes",
        "No",
        True,
    )
    post(owner, "review-withdraw", branch="work", reviewer=str(pat.id))
    assert change()["review"]["requests"] == []
