"""What a certified dataset promises: a branch takes no column away from it without a second person."""

import pytest
from django.urls import reverse

from datenstrecke.access.models import AuditEntry
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.projects.services.reviews import branch_approve
from datenstrecke.projects.tests.utils import CODE, folder_of
from datenstrecke.runs.services import contracts
from datenstrecke.runs.services.contracts import Breach, contract_get
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.runs.tests.utils import build, edit
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

AGG = "agg: {amount: SUM(amount)}"


@pytest.fixture
def certified(shop, inline):
    """`totals`, `out` and `doubled` are certified on `main`. The last one comes from Python code."""
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    flow = flow.replace("  totals:\n", "  totals:\n    trust: certified\n")
    flow = flow.replace("  out:\n", "  doubled:\n    trust: certified\n\n  out:\n    trust: certified\n") + CODE
    repositories.commit_write(
        folder_of("shop"), "main", {"flows/main.yaml": flow}, "Certify", "Olga", "olga@example.com"
    )
    repositories.branch_delete(folder_of("shop"), "work")
    repositories.branch_create(folder_of("shop"), "work", "main")
    return shop


def publish(project, actor, **options):
    return branch_publish(project=project, branch="work", build=False, actor=actor, **options)


def test_a_certified_dataset_loses_no_column_alone(certified, owner):
    edit(certified, owner, AGG, "agg: {total: SUM(amount)}")
    before = repositories.commit_get(folder_of("shop"), "main")
    with pytest.raises(ApplicationError, match="totals is certified and loses the column amount") as refused:
        publish(certified, owner)
    assert refused.value.code == "contract_broken"
    assert "somebody who has no commit on work" in refused.value.message
    # What is made from it loses the column as well.
    assert [item["detail"] for item in refused.value.extra] == ["out is certified and loses the column amount"]
    assert repositories.commit_get(folder_of("shop"), "main") == before
    commit = repositories.commit_get(folder_of("shop"), "work").id
    branch_approve(project=certified, branch="work", commit=commit, comment="", actor=UserFactory())
    assert publish(certified, owner).commit


def test_another_type_counts_and_a_new_column_does_not(certified, owner):
    edit(certified, owner, AGG, "agg: {amount: SUM(amount), n: COUNT(*)}")
    assert contract_get(project=certified, branch="work").breaches == []
    edit(certified, owner, "SUM(amount)", "COUNT(amount)")
    found = contract_get(project=certified, branch="work").breaches
    assert [(item.dataset, item.column, item.before) for item in found] == [
        ("totals", "amount", "Float64"),
        ("out", "amount", "Float64"),
    ]
    assert all("Int" in item.after for item in found)
    assert "its column amount changes from Float64 to " in found[0].text


def test_a_certified_dataset_that_is_gone_or_renamed_needs_somebody_else(certified, owner):
    edit(certified, owner, "\n  doubled:\n    trust: certified\n", "")
    edit(certified, owner, "outputs: {data: doubled}", "outputs: {data: twice}")
    assert contract_get(project=certified, branch="work").breaches == [Breach("doubled")]
    with pytest.raises(ApplicationError, match="doubled is certified and goes away"):
        publish(certified, owner)


def test_a_branch_cannot_take_the_label_away_for_itself(certified, owner):
    edit(certified, owner, AGG, "agg: {total: SUM(amount)}")
    edit(certified, owner, "    trust: certified\n", "")
    with pytest.raises(ApplicationError, match="totals is certified"):
        publish(certified, owner)


def test_without_a_certified_dataset_nobody_is_asked(shop, owner, inline, monkeypatch):
    edit(shop, owner, AGG, "agg: {total: SUM(amount)}")
    monkeypatch.setattr(contracts, "task_run", lambda **_: pytest.fail("a worker was asked"))
    assert publish(shop, owner).commit


def test_a_change_elsewhere_asks_no_worker(certified, owner, monkeypatch):
    edit(certified, owner, "  totals:\n", "  totals:\n    description: Per kind\n")
    files = [FileWrite("README.md", "Orders\n")]
    commit_create(project=certified, branch="work", message="Describe", files=files, actor=owner)
    monkeypatch.setattr(contracts, "task_run", lambda **_: pytest.fail("a worker was asked"))
    assert contract_get(project=certified, branch="work") == contracts.Contract()


def test_only_a_build_tells_what_python_code_gives(certified, owner, inline):
    build(certified, owner, inline, environment="prod")
    build(certified, owner, inline)
    # `prod` remembers the columns of its last build, which says nothing about the new code.
    edit(certified, owner, 'return orders.with_columns(pl.col("amount") * 2)', 'return orders.drop("amount")')
    assert contract_get(project=certified, branch="work").unknown == ["doubled"]
    with pytest.raises(ApplicationError, match="nobody can tell whether it keeps its columns before work has built"):
        publish(certified, owner)
    build(certified, owner, inline)
    found = contract_get(project=certified, branch="work")
    assert (found.breaches, found.unknown) == ([Breach("doubled", "amount", "Float64")], [])
    edit(certified, owner, 'return orders.drop("amount")', "return orders")
    build(certified, owner, inline)
    assert contract_get(project=certified, branch="work") == contracts.Contract()


def test_an_administrator_goes_on_alone_and_leaves_a_trace(certified, owner, client_of):
    edit(certified, owner, AGG, "agg: {total: SUM(amount)}")
    address = reverse("api:runs:branch-publish", args=["shop"])
    refused = client_of(owner).post(address, {"branch": "work"}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["code"]) == (400, "contract_broken")
    assert client_of(owner).post(address, {"branch": "work", "unreviewed": True}, format="json").status_code == 200
    entry = AuditEntry.objects.filter(operation="branch_publish").latest("id")
    assert (entry.outcome, entry.target) == ("allowed", "work without a review")


def test_the_contract_is_shown_before_publishing(certified, owner, client_of):
    edit(certified, owner, AGG, "agg: {total: SUM(amount)}")
    client = client_of(owner)
    address = reverse("api:runs:contract-get", args=["shop"], query={"branch": "work"})
    found = client.get(address).json()
    assert found["breaches"][0] == {
        "dataset": "totals", "column": "amount", "before": "Float64", "after": "",
        "certified": True, "readers": [], "unshared": False,
    }  # fmt: skip
    assert found["unknown"] == []
    repositories.commit_write(folder_of("shop"), "main", {"README.md": "Orders\n"}, "Describe", "Olga", "")
    assert client.get(address).json()["errors"][0]["code"] == "behind_main"
    nowhere = reverse("api:runs:contract-get", args=["shop"], query={"branch": "main"})
    assert client.get(nowhere).json()["errors"][0]["code"] == "unknown_ref"


def test_a_broken_flow_takes_nothing_away(certified):
    flow = repositories.file_read(folder_of("shop"), "work", "flows/main.yaml")[0]
    broken = {"flows/main.yaml": flow.replace("type: query", "type: qery")}
    repositories.commit_write(folder_of("shop"), "work", broken, "Break it", "Olga", "olga@example.com")
    with pytest.raises(ApplicationError, match=r"flows/main\.yaml:") as refused:
        contract_get(project=certified, branch="work")
    assert refused.value.code == "invalid_definition"
