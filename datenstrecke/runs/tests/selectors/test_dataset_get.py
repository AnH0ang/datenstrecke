import pytest

from datenstrecke.core.exceptions import ApplicationError, NotFoundError
from datenstrecke.runs.selectors.datasets import dataset_get
from datenstrecke.runs.selectors.snapshots import snapshot_export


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


def test_nothing_is_exported_before_the_first_build(shop):
    with pytest.raises(ApplicationError, match="totals has no rows in work"):
        snapshot_export(project=shop, environment="work", node="totals")
