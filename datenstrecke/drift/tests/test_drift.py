"""How far columns move away from a reference: the measures, the check with its bounds per column, and the bars."""

import json
from datetime import date, datetime, timedelta
from typing import Any

import polars as pl
import pytest
from pydantic import ValidationError

from datenstrecke.checks import BaseCheck, CheckResult, Subject
from datenstrecke.checks.bounds import Bounds, Verdict
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.expressions import Context
from datenstrecke.drift import column_compare
from datenstrecke.drift.distribution import distribution
from datenstrecke.projects.tests.folders import DAY, Folder
from datenstrecke.registry.questions.drift import ShowDrift

COUNT = 1000
BEFORE = pl.LazyFrame(
    {
        "x": [float(place) for place in range(COUNT)],
        "plan": ["free", "pro"] * (COUNT // 2),
        "active": [place % 4 == 0 for place in range(COUNT)],
        "seen": [date(2026, 1, 1) + timedelta(days=place % 100) for place in range(COUNT)],
        "note": [f"ticket {place}" for place in range(COUNT)],
    }
)
AFTER = BEFORE.with_columns(
    pl.col("x") + 400,
    pl.when(pl.col("x") < 100).then(pl.lit("gold")).otherwise("plan").alias("plan"),
    pl.col("seen").dt.offset_by("50d"),
    pl.concat_str(pl.lit("a much longer note about "), "note").alias("note"),
)


def judge(frame: pl.LazyFrame = AFTER, reference: pl.LazyFrame = BEFORE, **drift: Any) -> Verdict:
    check = BaseCheck.parse({"drift": {"against": "previous", **drift}})
    return check.verdict({}, Subject(frame, Context(DAY), references={"previous": reference}))


@pytest.mark.parametrize(
    ("column", "measure", "used", "value"),
    [
        ("x", "kolmogorov_smirnov", "kolmogorov_smirnov", 0.4),
        ("x", "total_variation", "total_variation", 0.4),
        # A category has no order, so it gets the measure that needs none.
        ("plan", "kolmogorov_smirnov", "total_variation", 0.1),
        ("plan", "total_variation", "total_variation", 0.1),
        ("active", "total_variation", "total_variation", 0),
        ("seen", "kolmogorov_smirnov", "kolmogorov_smirnov", 0.5),
    ],
)
def test_a_measure_between_0_and_1_is_a_share_of_the_rows(column: str, measure: Any, used: str, value: float) -> None:
    assert column_compare(BEFORE, AFTER, column, measure) == (used, pytest.approx(value, abs=0.002))


def test_nothing_in_common_is_1_and_the_same_is_0() -> None:
    other = BEFORE.with_columns(pl.col("x") + 5000, plan=pl.lit("gold"))
    for measure in ("jensen_shannon", "kolmogorov_smirnov", "total_variation"):
        assert column_compare(BEFORE, other, "plan", measure)[1] == pytest.approx(1)
        assert column_compare(BEFORE, BEFORE, "x", measure)[1] == pytest.approx(0)
    assert column_compare(BEFORE, other, "x", "kolmogorov_smirnov")[1] == pytest.approx(1)


def test_values_that_are_missing_now_are_drift() -> None:
    gaps = BEFORE.with_columns(pl.when(pl.col("x") >= 300).then("x"))
    assert column_compare(BEFORE, gaps, "x", "kolmogorov_smirnov")[1] == pytest.approx(0.3)


def test_a_column_that_is_empty_now_keeps_its_type() -> None:
    empty = BEFORE.with_columns(pl.lit(None).alias("x"))
    assert column_compare(BEFORE, empty, "x", "kolmogorov_smirnov") == ("kolmogorov_smirnov", pytest.approx(1))
    assert [bar.label for bar in distribution(BEFORE, empty, "x").bars][-1] == "(empty)"


def test_free_text_is_compared_by_its_length_and_only_when_it_is_named() -> None:
    assert {item.name for item in judge(columns=[]).columns} == {"x", "plan", "active"}
    other = BEFORE.with_columns(pl.col("note").str.replace("ticket", "letter"))
    assert column_compare(BEFORE, other, "note")[1] == pytest.approx(0)
    assert judge(columns=["note"]).status == "failed"


def test_a_moment_is_compared_with_a_day() -> None:
    moments = BEFORE.with_columns(pl.col("seen").cast(pl.Datetime("ms")))
    assert column_compare(BEFORE, moments, "seen")[1] == pytest.approx(0)


def test_every_column_has_its_result_and_the_worst_one_decides() -> None:
    verdict = judge(max_psi=5, warn=0.1)
    assert [item.name for item in verdict.columns] == ["x", "plan", "active"]
    assert (verdict.status, verdict.severity) == ("failed", "warn")
    assert verdict.detail == "x has PSI 3.178, expected at most 0.1. Also plan"
    assert judge(BEFORE).detail == "x has PSI 0"


def test_a_column_can_have_a_measure_and_bounds_of_its_own() -> None:
    verdict = judge(max_psi=100, warn=50, bounds={"plan": {"measure": "total_variation", "max": 0.05}})
    assert (verdict.status, verdict.severity, verdict.bounds) == ("failed", "error", Bounds(max=0.05))
    assert verdict.detail == "plan has a total variation of 0.1, expected at most 0.05"
    limits = {item.name: (item.measure, item.max, item.warn) for item in verdict.columns}
    assert limits == {"x": ("psi", 100, 50), "plan": ("total_variation", 0.05, None), "active": ("psi", 100, 50)}
    # Only the measure is named, so the usual bound of this measure counts.
    assert judge(bounds={"plan": {"measure": "total_variation"}}).columns[1].max == 0.1
    # With the measure of the check, what is left out comes from the check.
    assert judge(warn=0.05, bounds={"plan": {"max": 0.3}}).columns[1].warn == 0.05
    # A time is compared only because it is named here.
    assert "seen" in [item.name for item in judge(bounds={"seen": {"max": 9}}).columns]


def test_the_measure_of_a_check_brings_its_bound() -> None:
    assert {item.max for item in judge(measure="jensen_shannon").columns} == {0.1}
    assert judge(measure="kolmogorov_smirnov", max=0.5).status == "passed"


@pytest.mark.parametrize(
    ("drift", "message"),
    [
        ({"measure": "jensen_shannon", "max_psi": 0.3}, "`max_psi` belongs to the measure psi"),
        ({"max": 0.1, "max_psi": 0.3}, "`max_psi` belongs to the measure psi"),
        ({"columns": ["x"], "bounds": {"plan": {"max": 1}}}, "`bounds` names plan, which `columns` leaves out"),
        ({"bounds": {"plan": {"max": 1, "warn": 2}}}, "`warn` has to be smaller"),
        ({"measure": "kolmogorov_smirnov", "warn": 0.2}, "`warn` has to lie inside"),
    ],
)
def test_bounds_that_contradict_each_other(drift: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        judge(**drift)


def test_a_column_that_is_not_there_is_named() -> None:
    check = BaseCheck.parse({"drift": {"against": "previous", "columns": ["plann"]}})
    with pytest.raises(DefinitionError, match="Did you mean plan"):
        check.trial(Subject(BEFORE, Context(DAY)))
    known = judge(columns=["plan"], reference=BEFORE.drop("plan"))
    assert (known.status, known.detail) == ("failed", "previous has no column plan to compare with")


def test_old_results_still_load() -> None:
    old = '{"key": "k", "index": 0, "type": "drift", "label": "", "severity": "warn", "status": "failed", "value": 0.3}'
    result = CheckResult.model_validate(json.loads(old))
    assert (result.columns, result.about) == ([], "")


def test_the_bars_of_numbers_hold_every_row() -> None:
    far = AFTER.with_columns(pl.when(pl.col("x") == 400).then(1e9).otherwise("x").alias("x"))
    found = distribution(BEFORE, far, "x")
    assert (found.kind, len(found.bars)) == ("number", 16)
    assert sum(bar.before for bar in found.bars) == pytest.approx(1)
    assert sum(bar.after for bar in found.bars) == pytest.approx(1)
    # One value far out does not press the others into one bar.
    assert (found.bars[0].title, found.bars[-1].title) == ("up to 96", "1304 and more")
    assert found.bars[0].after == 0


def test_the_bars_of_small_numbers_have_the_digits_that_tell_them_apart() -> None:
    shares = pl.LazyFrame({"p": [0.0004 + place / 1000 for place in range(950)]})
    labels = [bar.label for bar in distribution(shares, shares, "p").bars]
    assert labels[:3] == ["0.009", "0.068", "0.126"]
    assert len(set(labels)) == 16


def test_the_bars_of_a_few_values_and_of_categories() -> None:
    faults = pl.LazyFrame({"n": [2, 0, 1, 1, None], "kind": ["b", "a", "b", None, "b"]})
    found = distribution(faults, faults, "n")
    assert [(bar.label, bar.before) for bar in found.bars] == [("0", 0.2), ("1", 0.4), ("2", 0.2), ("(empty)", 0.2)]
    assert [bar.label for bar in distribution(faults, faults, "kind").bars] == ["b", "a", "(empty)"]
    many = pl.LazyFrame({"kind": [f"k{place % 20:02}" for place in range(200)]})
    last = distribution(many, many, "kind").bars[-1]
    assert (last.label, last.before) == ("(others)", pytest.approx(0.4))


def test_the_bars_of_days_are_named_by_their_day() -> None:
    found = distribution(BEFORE, AFTER, "seen")
    assert (found.kind, found.bars[0].label) == ("time", "2026-01-02")
    moments = pl.LazyFrame({"at": [datetime(2026, 1, 1, hour, 30) for hour in range(20)]})
    assert distribution(moments, moments, "at").bars[0].label == "2026-01-01 00:30"


FLOW = """\
datasets:
  orders: {connection: files, path: orders.parquet}
  named:
    checks:
      - drift: {against: previous, max_psi: 2, bounds: {kind: {measure: total_variation, max: 0.4}}}

transforms:
  name_orders:
    type: query
    inputs: {data: orders}
    outputs: {data: named}
    ops: [{filter: id >= 0}]
"""


def test_a_build_remembers_the_drift_of_every_column_also_when_it_was_stopped(folder: Folder) -> None:
    folder.write("flows/main.yaml", FLOW)

    def orders(kinds: str) -> str:
        frame = pl.DataFrame({"id": range(100), "kind": list(kinds) * 25})
        frame.write_parquet(folder.root / "data/orders.parquet")
        return folder.build()["name_orders"]

    assert [orders("aabb"), orders("aaab"), orders("cccc")] == ["built", "built", "failed"]
    records = folder.local().store().history_list("dev", "named")
    assert [(item.status, item.rows) for item in records] == [("passed", 100), ("passed", 100), ("failed", 100)]
    kinds = [column for item in records for check in item.checks for column in check.columns if column.name == "kind"]
    assert [(column.value, column.max, column.status) for column in kinds] == [
        (0.25, 0.4, "passed"),
        (1, 0.4, "failed"),
    ]
    assert records[-1].checks[0].about == "previous"
    # A new bound lets the same snapshot through. It then counts once, as one that passed.
    folder.replace("flows/main.yaml", "max: 0.4", "max: 1")
    folder.replace("flows/main.yaml", "max_psi: 2", "max_psi: 20")
    folder.build()
    assert [item.status for item in folder.local().store().history_list("dev", "named")] == ["passed"] * 3


LEARNED = """\
datasets:
  people: {connection: files, path: people.parquet}
  today: {connection: files, path: people.parquet, stored: true}
  scores:
    checks: [{drift: {against: m}}]
  features:
    checks: [{drift: {against: m}}]

transforms:
  prepare: {type: query, inputs: {data: people}, outputs: {data: features}, ops: [{filter: x >= 0}]}
  fit:
    type: train
    inputs: {data: people}
    outputs: {model: m}
    rebuild: explicit
    target: y
    estimator: sklearn.tree.DecisionTreeClassifier
  score: {type: predict, inputs: {model: m, data: today}, outputs: {data: scores}}
"""


@pytest.mark.xdist_group("monitoring")
def test_a_check_that_can_never_judge_does_not_pass(folder: Folder) -> None:
    rows = pl.DataFrame({"x": [float(place) for place in range(200)]}).with_columns(y=pl.col("x") > 90)
    rows.write_parquet(folder.root / "data/people.parquet")
    folder.write("flows/main.yaml", LEARNED)

    def said(dataset: str) -> tuple[str, str, str]:
        result = folder.local().store().history_list("dev", dataset)[-1].checks
        return (result[0].status, result[0].severity, result[0].detail) if result else ("passed", "", "")

    message = "m learns from people. people keeps no snapshot to compare with. Set `stored: true` on it"
    found = [item for item in folder.check().diagnostics if item.code == "no_reference"]
    assert {(item.node, item.message, item.severity, item.field) for item in found} == {
        (name, message, "warning", "checks.0.drift.against") for name in ("scores", "features")
    }
    # A model that was never trained can still come, so the first build passes.
    assert folder.build(["features"])["prepare"] == "built"
    assert said("features") == ("passed", "", "")
    # It only warns, so that no build stops that went through until now.
    assert folder.build(["m", "scores"])["score"] == "built"
    reason = "m learned from people, which keeps no snapshot to compare with"
    assert said("scores") == ("failed", "warn", reason)
    question = ShowDrift(node="scores", fingerprint=folder.local().current()["scores"], model="m")
    with pytest.raises(StepError, match=reason):
        question.answer(folder.workspace())

    # Once there is a snapshot of the rows, the same scores are judged again.
    folder.replace("flows/main.yaml", "people.parquet}", "people.parquet, stored: true}")
    assert not [item for item in folder.check().diagnostics if item.code == "no_reference"]
    folder.build(["m", "scores"])
    assert said("scores") == ("passed", "error", "y has PSI 0")


@pytest.mark.parametrize(("name", "warns"), [("orders", True), ("named", False)])
def test_a_table_without_a_snapshot_is_nothing_to_compare_with(folder: Folder, name: str, warns: bool) -> None:
    pl.DataFrame({"id": range(9), "kind": ["a"] * 9}).write_parquet(folder.root / "data/orders.parquet")
    flow = FLOW.replace("against: previous, max_psi: 2", "against: other, max_psi: 2").replace("other,", f"{name},")
    if name == "named":
        flow = flow.replace("against: named", "against: previous")
    folder.write("flows/main.yaml", flow)
    assert [item.code for item in folder.check().diagnostics] == (["no_reference"] if warns else [])
    assert folder.build()["name_orders"] == "built"
    (record,) = folder.local().store().history_list("dev", "named")
    assert record.status == ("warned" if warns else "passed")
