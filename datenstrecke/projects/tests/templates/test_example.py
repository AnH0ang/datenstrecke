"""The golden project: the example must keep its schemas, plans and check results."""

import pickle
from datetime import date

import polars as pl
import pytest

from datenstrecke.core.formatting import document_format
from datenstrecke.drift import column_compare
from datenstrecke.flows.flowtest import flow_tests_run
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.reports.reading import report_read

pytestmark = pytest.mark.xdist_group("example")


def test_every_step_was_built(built_example: Folder) -> None:
    statuses = built_example.statuses  # type: ignore[attr-defined]
    assert {name for name, status in statuses.items() if status == "inlined"} == {"customers", "events"}
    assert {status for name, status in statuses.items()} == {"inlined", "built"}


def test_plan_after_a_build_has_no_work(built_example: Folder) -> None:
    assert not built_example.plan().work


def test_the_weekly_plan_keeps_the_model(built_example: Folder) -> None:
    assert built_example.actions(["churn_scores"], day=date(2026, 12, 27)) == {
        "customers": "inline", "events": "inline", "summarize_activity": "reuse", "join_features": "build",
        "bin_recency": "build", "train_churn": "keep", "score_customers": "build",
    }  # fmt: skip


def test_the_scores_are_in_the_warehouse(built_example: Folder) -> None:
    scores = pl.read_parquet(built_example.root / "data/warehouse/ml/churn_scores.parquet")
    assert (scores.height, "probability" in scores.columns) == (1_500, True)
    assert built_example.project().kinds["evaluation"] == "evaluation"


def test_every_item_of_the_report_has_numbers(built_example: Folder) -> None:
    items = report_read(built_example.workspace(), "churn").items
    assert [item.error for item in items if item.error] == []
    assert all(item.table or (item.chart and item.chart.points) for item in items)


def test_check_is_clean_and_knows_the_schemas(built_example: Folder) -> None:
    checked = built_example.check()
    assert checked.diagnostics == []
    assert checked.schemas["features"] == {
        "customer_id": "Int64", "plan": "String", "country": "String", "churned": "Boolean", "n_events": "Int64",
        "n_purchases": "Int64", "spend": "Float64", "tenure_days": "Int64", "days_since_seen": "Int64",
    }  # fmt: skip
    assert checked.schemas["churn_scores"]["probability"] == "Float64"
    assert checked.schemas["churn_test"] == checked.schemas["features_binned"]
    assert len(checked.ops["join_features"]) == 4


def test_the_model_is_registered_and_good(built_example: Folder) -> None:
    local = built_example.local()
    manifest = local.store().manifest_get("churn_model", local.current()["churn_model"])
    assert manifest
    assert manifest.model
    assert manifest.model.version == "1"
    assert (manifest.kind, manifest.transform, manifest.output) == ("model", "train_churn", None)
    assert manifest.model.trained_on == f"churn_train@{local.current()['churn_train']}"
    mlflow = local.tracker().connect()
    version = mlflow.MlflowClient().get_model_version("churn_model", "1")
    run = mlflow.get_run(version.run_id)
    assert run.data.tags["datenstrecke.fingerprint"] == manifest.fingerprint
    assert run.inputs.dataset_inputs[0].dataset.digest == manifest.model.trained_on.split("@")[1]
    assert 0.7 < manifest.metrics["roc_auc"] < 0.95


def test_a_failing_metric_check_blocks_the_version(example: Folder) -> None:
    before = example.local().current()["evaluation"]
    example.replace("flows/model.yaml", "min: 0.75", "min: 0.999")
    assert example.build(["evaluation"])["evaluate_churn"] == "failed"
    assert example.local().current()["evaluation"] == before


def test_exported_code_is_a_valid_step(built_example: Folder) -> None:
    workspace = built_example.workspace()
    code = workspace.project.transforms["join_features"].export("join_features", workspace.context)
    space: dict = {}
    exec(code, space)
    frames = {"data": built_example.frame("customers"), "activity": built_example.frame("activity")}
    exported = space["join_features"](**frames).collect().sort("customer_id")
    assert exported.equals(built_example.frame("features").collect().sort("customer_id"))


def test_flow_tests_pass(built_example: Folder) -> None:
    results = flow_tests_run(built_example.workspace())
    assert len(results) == 2
    assert all(result.passed for result in results), results


def test_the_files_are_formatted(built_example: Folder) -> None:
    for path in ("datenstrecke.yaml", "flows/features.yaml", "flows/model.yaml"):
        text = (built_example.root / path).read_text()
        assert document_format(text) == text


def test_steps_are_described_without_an_import(built_example: Folder) -> None:
    step = built_example.project().functions["steps.features:bin_recency"]
    assert (step.file, step.inputs, step.outputs) == ("steps/features.py", {"features": "lazy"}, {"data": "lazy"})
    assert [(param.name, param.type, param.required) for param in step.params] == [("edges", "list[int]", True)]


def test_steps_and_notebooks_read_snapshots(built_example: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    import datenstrecke as ds

    monkeypatch.chdir(built_example.root / "notebooks")
    assert ds.dataset("features").collect().height == 1_500
    assert ds.dataset("churn_test").collect().height < 500
    assert ds.model("churn_model").features[0] == "plan"


def test_a_model_does_not_depend_on_datenstrecke(built_example: Folder) -> None:
    import datenstrecke as ds

    local = built_example.local()
    manifest = local.store().manifest_get("churn_model", local.current()["churn_model"])
    assert manifest
    assert manifest.model
    model = local.tracker().model_load(manifest.model, {})
    assert isinstance(model, ds.Model)
    assert b"datenstrecke" not in pickle.dumps(model.estimator)


def test_drift() -> None:
    before = pl.LazyFrame({"x": list(range(1000)), "c": ["a", "b"] * 500})
    after = pl.LazyFrame({"x": [value + 400 for value in range(1000)], "c": ["a", "z"] * 500})
    assert column_compare(before, before, "x")[1] == pytest.approx(0)
    assert column_compare(before, after, "x")[1] > 0.2
    assert column_compare(before, after, "c")[1] > 0.2


def test_drift_counts_nan_as_null() -> None:
    gaps, nans = (pl.LazyFrame({"x": [*map(float, range(60)), *[gap] * 40]}) for gap in (None, float("nan")))
    assert column_compare(gaps, nans, "x")[1] == pytest.approx(0)
    assert column_compare(nans, gaps, "x")[1] == pytest.approx(0)
