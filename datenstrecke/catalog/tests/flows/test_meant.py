"""`shop` was built before it shares anything. A reader gets no rows from before somebody has cleaned them."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.catalog.selectors.search import catalog_search
from datenstrecke.catalog.selectors.sharing import shared_list, shared_resolve
from datenstrecke.catalog.tests.utils import READS, commit, problems, rows, shared
from datenstrecke.projects import repositories
from datenstrecke.projects.services.projects import project_create
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.tests.utils import build, edit, statuses
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

NOTHING = ["shop/totals has no snapshot in prod yet"]
PATH = "flows/main.yaml"


def flow_of(branch: str = "main") -> str:
    return repositories.file_read(folder_of("shop"), branch, PATH)[0]


def replaced(old: str, new: str, path: str = PATH) -> None:
    text = repositories.file_read(folder_of("shop"), "main", path)[0]
    assert old in text
    commit("shop", text.replace(old, new), path)


def clean() -> None:
    """The dataset itself loses rows."""
    replaced("agg: {amount: SUM(amount)}", "agg: {amount: SUM(amount)}\n      - filter: kind = 'a'")


def clean_above() -> None:
    """A step before it does it, which keeps no snapshot."""
    better = "  better: {type: query, inputs: {data: orders}, outputs: {data: good}, ops: [{filter: kind = 'a'}]}\n"
    replaced("transforms:\n", f"transforms:\n{better}")
    replaced("inputs: {data: orders}\n", "inputs: {data: good}\n")
    replaced("datasets:\n", "datasets:\n  good: {stored: false}\n\n")


def clean_source() -> None:
    """Another file is read, under the same name."""
    replaced("path: orders.parquet", "path: good.parquet")


def clean_with_a_parameter() -> None:
    """Nothing changes in the flow. The value stands in the manifest."""
    replaced('default: ""', "default: b", "datenstrecke.yaml")


@pytest.fixture
def finance(shop, owner, inline):
    """`finance` reads `totals`, which `shop` has in `prod` and shares with nobody."""
    manifest = repositories.file_read(folder_of("shop"), "main", "datenstrecke.yaml")[0]
    params = 'params:\n  without:\n    type: string\n    default: ""\n'
    commit("shop", f"{manifest}\n{params}", "datenstrecke.yaml")
    replaced("agg: {amount: SUM(amount)}", "agg: {amount: SUM(amount)}\n      - filter: kind <> ${params.without}")
    orders = shop.data_folder / "files"
    (orders / "good.parquet").write_bytes((orders / "orders.parquet").read_bytes())
    assert build(shop, owner, inline, environment="prod").status == "succeeded"
    project = project_create(slug="finance", actor=owner)
    commit("finance", READS)
    return project


@pytest.mark.parametrize("cleaning", [clean, clean_above, clean_source, clean_with_a_parameter])
def test_rows_from_before_the_cleaning_are_not_shared(shop, finance, owner, inline, client_of, cleaning):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=finance)
    cleaning()
    shared("shop", "totals", "[finance]")
    # The old rows are still what `prod` of `shop` holds.
    assert rows(shop, "totals")["kind"].to_list() == ["a", "b"]
    assert problems(finance) == NOTHING
    run = build(finance, owner, inline, environment="prod")
    assert (run.status, "no snapshot in prod yet" in run.nodes.get(node="biggest").error) == ("failed", True)
    [found] = shared_list(project=finance)
    assert (found.rows, found.columns, found.built_at) == (None, [], None)
    [state] = [item for item in node_state_list(project=finance, environment="prod") if item.node == "sales"]
    assert (state.columns, state.origin) == ([], None)
    assert catalog_search(user=user, text="amount", limit=8) == []
    profile = reverse("api:explorations:profile-get", args=["finance", "sales"], query={"env": "prod"})
    assert client_of(owner).get(profile).status_code == 400
    assert build(shop, owner, inline, environment="prod").status == "succeeded"
    assert problems(finance) == []
    assert build(finance, owner, inline, environment="prod").status == "succeeded"
    assert rows(finance, "top").equals(rows(shop, "totals").sort("amount", descending=True))


def test_what_stays_as_it_is_can_be_read_at_once(shop, finance, owner, inline):
    """Nobody has to build again only because a dataset is shared. Descriptions and checks change no rows either."""
    replaced("  totals:\n", "  totals:\n    shared: [finance]\n    description: Sums\n")
    assert problems(finance) == []
    # And from then on, a new definition stops nobody.
    clean()
    replaced("agg: {amount: SUM(amount)}", "agg: {amount: MAX(amount)}")
    assert problems(finance) == []
    build(finance, owner, inline, environment="prod")
    assert rows(finance, "top")["amount"].to_list() == [4.0, 2.0]


def test_what_a_branch_shares_counts_for_nothing(shop, finance, owner, inline):
    """The branch has shared the rows as they are, and built them. `main` has only ever shared the clean ones."""
    repositories.merge(
        folder_of("shop"), source="main", target="work", message="Update", author="Olga", email="owner@example.com"
    )
    edit(shop, owner, "  totals:\n", "  totals:\n    shared: [finance]\n")
    build(shop, owner, inline)
    clean()
    shared("shop", "totals", "[finance]")
    assert problems(finance) == NOTHING


def test_sharing_that_was_taken_back_counts_for_nothing(shop, finance):
    """Somebody has seen that too much was shared, has stopped it, and shares again once it is clean."""
    before = flow_of()
    shared("shop", "totals", "[finance]")
    assert problems(finance) == []
    commit("shop", before)
    clean()
    shared("shop", "totals", "[finance]")
    assert problems(finance) == NOTHING


def test_a_build_that_changes_nothing_is_enough(shop, finance, owner, inline):
    """The commit that it was first built from cannot be read, such as one from an old version of the format."""
    shop.snapshots.filter(node="totals").update(commit="0" * 40)
    shared("shop", "totals", "[finance]")
    assert problems(finance) == NOTHING
    assert statuses(build(shop, owner, inline, environment="prod"))["sum_up"] == "reused"
    assert problems(finance) == []
    # A build on a branch says nothing about `main`.
    shop.runs.filter(environment="prod").update(environment="work")
    assert problems(finance) == NOTHING


def test_only_what_main_was_since_the_run_counts(shop, finance):
    """The run was asked for after `main` had got the clean definition, and still built the old one. Nobody knows how,
    so nobody gets it."""
    shared("shop", "totals", "[finance]")
    clean()
    assert problems(finance) == []
    later = timezone.now() + timedelta(hours=1)
    shop.snapshots.update(built_at=later)
    shop.runs.update(created_at=later)
    assert problems(finance) == NOTHING


def test_a_mistake_elsewhere_in_the_project_stops_no_reader(shop, finance):
    shared("shop", "totals", "[finance]")
    commit("shop", "transforms: {x: {type: nothing}}\n", "flows/broken.yaml")
    assert problems(finance) == []


def test_every_reader_waits_for_itself(shop, finance, owner):
    """`finance` could read the old rows, and `other` is new."""
    shared("shop", "totals", "[finance]")
    clean()
    replaced("[finance]", "[finance, other]")
    other = project_create(slug="other", actor=owner)
    commit("other", READS)
    assert (problems(finance), problems(other)) == ([], NOTHING)


def test_a_plan_cannot_ask_for_an_older_snapshot(shop, finance, owner, inline):
    """The plan comes from a process that runs the code of the reader."""
    old = shop.snapshots.get(node="totals").fingerprint
    clean()
    shared("shop", "totals", "[finance]")
    build(shop, owner, inline, environment="prod")
    for pinned, found in ((old, ""), (shop.pointers.get(node="totals", environment="prod").fingerprint, "new")):
        answer = shared_resolve(project=finance, paths=["shop/totals"], pinned={"shop/totals": pinned})
        assert bool(answer["shop/totals"]["file"]) == bool(found)
