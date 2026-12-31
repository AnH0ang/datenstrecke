from datetime import timedelta

import pytest
from django.utils import timezone

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.selectors.datasets import dataset_get
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.tests.factories import PointerFactory, SnapshotFactory


def test_a_dataset_is_known_before_its_first_build(shop):
    dataset = dataset_get(project=shop, environment="work", node="out")
    assert (dataset.state.check_status, dataset.columns, dataset.history, dataset.report) == ("none", [], [], None)
    assert (dataset.upstream, dataset.downstream) == (["orders", "totals"], [])
    assert dataset.place == {"connection": "files", "target": "out/totals.parquet", "mode": "replace", "written": True}
    assert dataset_get(project=shop, environment="work", node="totals").place is None


@pytest.mark.parametrize("node", ["sum_up", "nope"])
def test_only_datasets_have_details(shop, node):
    with pytest.raises(NotFoundError):
        dataset_get(project=shop, environment="work", node=node)


@pytest.mark.parametrize(
    ("environment", "hours", "outdated"), [("prod", 27, True), ("prod", 25, False), ("work", 27, False)]
)
def test_only_prod_has_to_keep_the_promised_age(shop, environment, hours, outdated):
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    promised = {"flows/main.yaml": flow.replace("  totals:\n", "  totals:\n    max_age: 26h\n")}
    for branch in ("main", "work"):
        repositories.commit_write(folder_of("shop"), branch, promised, "Promise", "Olga", "")
    snapshot = SnapshotFactory(project=shop, built_at=timezone.now() - timedelta(hours=hours))
    PointerFactory(snapshot=snapshot, environment=environment)
    states = {state.node: state for state in node_state_list(project=shop, environment=environment)}
    assert (states["totals"].max_age, states["totals"].outdated) == ("26h", outdated)
    assert (states["out"].max_age, states["out"].outdated) == ("", False)
