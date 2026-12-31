import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.tests.utils import service_sign_in
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.services.reviews import branch_approve
from datenstrecke.projects.tests.utils import folder_of, rules_set
from datenstrecke.runs.models import Approval
from datenstrecke.runs.selectors.approvals import approval_refusal
from datenstrecke.runs.selectors.inbox import inbox_list
from datenstrecke.runs.selectors.runs import run_get_detail
from datenstrecke.runs.services import publishing
from datenstrecke.runs.services.approvals import approval_decide
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.runs.services.runs import run_create
from datenstrecke.runs.services.triggers import trigger_run, trigger_start
from datenstrecke.runs.tests.utils import edit, manifest_add
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_a_publish_waits_for_somebody_else(shop, owner, inline):
    rules_set(shop, "publish: true")
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    with pytest.raises(ApplicationError, match="work needs the approval of somebody") as refused:
        branch_publish(project=shop, branch="work", build=False, actor=owner)
    assert refused.value.code == "review_missing"
    commit = repositories.commit_get(folder_of("shop"), "work").id
    branch_approve(project=shop, branch="work", commit=commit, comment="", actor=UserFactory())
    branch_publish(project=shop, branch="work", build=False, actor=owner)
    assert "MAX(amount)" in repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]


def test_nobody_is_a_second_person_with_a_token_of_their_own(shop, owner, inline, client_of):
    rules_set(shop, "publish: true")
    session = client_of(owner)
    names = ["shop"]
    address = reverse("api:authentication:service-account-create", args=names)
    account = session.post(address, {"name": "ci"}, format="json").json()["id"]
    BindingFactory(user_id=account, project=shop, role_name="developer")
    address = reverse("api:authentication:service-token-create", args=[*names, account])
    made = session.post(address, {"name": "ci", "scopes": ["flow:write"]}, format="json").json()
    text, base = repositories.file_read(folder_of("shop"), "work", "flows/main.yaml")
    file = {"path": "flows/main.yaml", "content": text.replace("SUM(amount)", "MAX(amount)"), "base_hash": base}
    robot = APIClient(headers={"Authorization": f"Bearer {made['secret']}"})
    address = reverse("api:projects:commit-create", args=names)
    assert robot.post(address, {"branch": "work", "files": [file]}, format="json").status_code == 200
    address = reverse("api:authentication:service-token-revoke", args=[*names, made["token"]["id"]])
    assert session.post(address).status_code == 200

    body = {"branch": "work", "commit": repositories.commit_get(folder_of("shop"), "work").id}
    refused = session.post(reverse("api:projects:branch-approve", args=names), body, format="json")
    assert refused.json()["errors"][0]["code"] == "own_branch"
    refused = session.post(reverse("api:runs:branch-publish", args=names), {"branch": "work"}, format="json")
    assert refused.json()["errors"][0]["code"] == "review_missing"


def test_a_branch_cannot_switch_the_rule_off_for_itself(shop, owner, inline):
    rules_set(shop, "publish: true")
    edit(shop, owner, "publish: true", "publish: false", path="datenstrecke.yaml")
    with pytest.raises(ApplicationError, match="needs the approval"):
        branch_publish(project=shop, branch="work", build=False, actor=owner)


def test_a_commit_that_comes_during_the_checks_is_not_published(shop, owner, inline, monkeypatch):
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    run = publishing.task_run

    def slow(*, task, **values):
        if task == "test":
            edit(shop, owner, "MAX(amount)", "MIN(amount)")
        return run(task=task, **values)

    monkeypatch.setattr(publishing, "task_run", slow)
    branch_publish(project=shop, branch="work", build=False, actor=owner)
    assert "MAX(amount)" in repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    assert "MIN(amount)" in repositories.file_read(folder_of("shop"), "work", "flows/main.yaml")[0]


def test_only_an_administrator_of_the_instance_goes_on_without_a_review(shop, owner, inline, client_of):
    rules_set(shop, "publish: true")
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    admin = UserFactory()
    BindingFactory(user=admin, role_name="admin", project=shop)
    address = reverse("api:runs:branch-publish", args=["shop"])
    refused = client_of(admin).post(address, {"branch": "work", "unreviewed": True}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope instance:admin")
    assert client_of(owner).post(address, {"branch": "work"}, format="json").status_code == 400
    assert client_of(owner).post(address, {"branch": "work", "unreviewed": True}, format="json").status_code == 200
    entries = AuditEntry.objects.filter(operation="branch_publish").order_by("id")
    assert [(entry.outcome, entry.target) for entry in entries] == [
        ("denied", "work without a review"), ("failed", "work"), ("allowed", "work without a review"),
    ]  # fmt: skip


def test_an_approval_of_a_branch_is_in_the_audit_log(shop, owner, client_of):
    rules_set(shop, "publish: true")
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    reviewer = UserFactory(first_name="Pat", last_name="")
    BindingFactory(user=reviewer, role_name="operator", project=shop)
    client, commit = client_of(reviewer), repositories.commit_get(folder_of("shop"), "work").id
    query = reverse("api:projects:change-get", args=["shop"], query={"branch": "work"})
    before = client.get(query).json()["review"]
    assert (before["required"], before["missing"], before["authors"]) == (True, True, ["owner@example.com"])
    address = reverse("api:projects:branch-approve", args=["shop"])
    answer = client.post(address, {"branch": "work", "commit": commit, "comment": "Fine"}, format="json")
    assert answer.json() == {"reviewer": "Pat", "commit": commit}
    entry = AuditEntry.objects.latest("id")
    assert (entry.operation, entry.principal, entry.target) == (
        "branch_approve", reviewer.email, f"work at {commit[:7]}",
    )  # fmt: skip
    after = client.get(query).json()["review"]
    assert not after["missing"]
    assert [(item["reviewer"], item["comment"], item["counts"]) for item in after["approvals"]] == [
        ("Pat", "Fine", True)
    ]


def test_whoever_started_a_run_does_not_decide(shop, owner, inline):
    rules_set(shop, "approval: true")
    edit(shop, owner, "- unique: [kind]", "- approval: work")
    run = run_create(project=shop, environment="work", actor=owner)
    assert inline(str(run.id)) == "waiting"
    item = inbox_list(user=owner)[0]
    assert (item.can_decide, item.needs_other) == (False, True)
    assert run_get_detail(project=shop, environment="work", run=run.id, user=owner).needs_other
    with pytest.raises(ApplicationError, match="A person who did not start the run") as refused:
        approval_decide(run=run, node="totals", approve=True, comment="", actor=owner)
    assert refused.value.code == "own_run"
    other = UserFactory()
    assert not run_get_detail(project=shop, environment="work", run=run.id, user=other).needs_other
    approval_decide(run=run, node="totals", approve=True, comment="", actor=other)
    assert Approval.objects.get().decided_by == other


def test_whoever_made_the_token_of_a_run_does_not_decide(shop, owner, inline):
    rules_set(shop, "approval: true")
    edit(shop, owner, "- unique: [kind]", "- approval: work")
    run = run_create(project=shop, environment="work", actor=service_sign_in(shop, owner))
    assert inline(str(run.id)) == "waiting"
    item = inbox_list(user=owner)[0]
    assert (item.can_decide, item.needs_other) == (False, True)
    assert item.refusal == "You made the token that started the run, so somebody else has to decide"
    assert run_get_detail(project=shop, environment="work", run=run.id, user=owner).refusal == item.refusal
    with pytest.raises(ApplicationError, match="You made the token"):
        approval_decide(run=run, node="totals", approve=True, comment="", actor=owner)
    approval_decide(run=run, node="totals", approve=True, comment="", actor=UserFactory())


def test_nobody_decides_about_a_run_whose_token_names_nobody(shop, owner, inline):
    rules_set(shop, "approval: true")
    account = service_sign_in(shop, owner)
    account.token_maker = None
    run = run_create(project=shop, environment="work", actor=account)
    assert approval_refusal(run=run, user=UserFactory()).startswith("Nobody can decide")


def test_a_branch_has_no_rule_of_its_own_for_approvals(shop, owner, inline):
    edit(shop, owner, "project: shop", "project: shop\nreview: {approval: true}", path="datenstrecke.yaml")
    edit(shop, owner, "- unique: [kind]", "- approval: work")
    run = run_create(project=shop, environment="work", actor=owner)
    assert inline(str(run.id)) == "waiting"
    approval_decide(run=run, node="totals", approve=True, comment="", actor=owner)
    assert Approval.objects.get().decided_by == owner


def test_a_run_that_an_event_started_belongs_to_nobody(shop, owner, inline):
    rules_set(shop, "approval: true")
    manifest_add("triggers:\n  upload: {webhook: true, build: [totals]}\n")
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    files = {"flows/main.yaml": flow.replace("- unique: [kind]", "- approval: prod")}
    repositories.commit_write(folder_of("shop"), "main", files, "Ask", "Olga", "")
    called = trigger_start(project=shop, name="upload")
    assert inline(str(called.id)) == "waiting"
    assert not approval_refusal(run=called, user=owner)
    # Nor does the account of the triggers decide about what it has started.
    assert approval_refusal(run=called, user=called.created_by)
    pressed = trigger_run(project=shop, name="upload", actor=owner)
    assert approval_refusal(run=pressed, user=owner)
