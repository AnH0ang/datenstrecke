"""What each check says about a snapshot, and how it stands in the way of the pointer."""

import math
from datetime import date, datetime, timedelta
from typing import Any

import polars as pl
import pytest
from pydantic import ValidationError

from datenstrecke.checks import BaseCheck, CheckResult, Subject
from datenstrecke.checks.bounds import Bounds, Verdict, figure
from datenstrecke.core.expressions import Context
from datenstrecke.flows.preview import preview_read
from datenstrecke.projects.tests.folders import DAY, Folder
from datenstrecke.runs.payload import PreviewRequest
from datenstrecke.runs.verify import aggregate
from datenstrecke.snapshots.history import KEPT, Build
from datenstrecke.snapshots.manifest import Manifest, Output, Parts
from datenstrecke.snapshots.proposals import Proposal, proposals
from datenstrecke.snapshots.statistics import statistics
from datenstrecke.snapshots.store import Store

CONTEXT = Context(DAY)
PEOPLE = pl.LazyFrame(
    {
        "id": [1, 2, 3, 3],
        "mail": ["a@x", None, "c@x", "d@x"],
        "phone": [None, None, "3", "4"],
        "plan": ["free", "pro", "gold", None],
        "amount": [10.0, 20.0, float("nan"), 60.0],
    }
)


def judge(check: dict[str, Any], frame: pl.LazyFrame = PEOPLE, **subject: Any) -> Verdict:
    parsed = BaseCheck.parse(check)
    values = aggregate(frame, {"check": parsed}, CONTEXT).get("check", {})
    return parsed.verdict(values, Subject(frame, CONTEXT, **subject))


def said(check: dict[str, Any], frame: pl.LazyFrame = PEOPLE, **subject: Any) -> tuple[str, str]:
    verdict = judge(check, frame, **subject)
    return ("warned" if verdict.status == "failed" and verdict.severity == "warn" else verdict.status), verdict.detail


@pytest.mark.parametrize(
    ("name", "value"),
    [("min", 10), ("max", 60), ("mean", 30), ("median", 20), ("sum", 90), ("std", 700**0.5), ("distinct", 4)],
)
def test_a_statistic_leaves_out_what_is_no_number(name: str, value: float) -> None:
    verdict = judge({"statistic": {"column": "amount", "name": name, "min": value, "max": value}})
    assert (verdict.status, verdict.value) == ("passed", pytest.approx(value))


def test_a_statistic_says_what_was_expected() -> None:
    mean = {"column": "amount", "name": "mean"}
    assert said({"statistic": {**mean, "min": 40}}) == ("failed", "mean of amount is 30, expected at least 40")
    assert said({"statistic": {**mean, "max": 20.5}}) == ("failed", "mean of amount is 30, expected at most 20.5")
    ninth = {"column": "amount", "name": "quantile", "quantile": 0.9, "max": 50}
    assert said({"statistic": ninth}) == ("failed", "0.9 quantile of amount is 52, expected at most 50")
    # Null is no value of its own.
    assert said({"statistic": {"column": "plan", "name": "distinct", "max": 3}})[0] == "passed"
    empty = said({"statistic": {**mean, "min": 0}}, PEOPLE.clear())
    assert empty == ("failed", "There is no mean of amount. The column has too few values, or infinite ones")
    # An endless number is no JSON, so it never becomes the value of a result.
    endless = pl.LazyFrame({"amount": [1.0, float("inf")]})
    assert judge({"statistic": {**mean, "min": 0}}, endless).value is None
    assert judge({"usual": mean}, endless).value is None


@pytest.mark.parametrize(
    ("check", "message"),
    [
        ({"statistic": {"column": "amount", "name": "mean"}}, "Give min, max or both"),
        ({"statistic": {"column": "amount", "name": "quantile", "max": 1}}, "Give `quantile` a share"),
        ({"statistic": {"column": "amount", "name": "mean", "quantile": 0.5, "max": 1}}, "Give `quantile` a share"),
        ({"row_count": {"min": 10, "warn": {"min": 5}}}, "`warn` has to lie inside"),
        ({"metric": {"name": "mae", "max": 5, "warn": {"max": 6}}}, "`warn` has to lie inside"),
        ({"drift": {"against": "previous", "max_psi": 0.2, "warn": 0.3}}, "`warn` has to lie inside"),
        ({"freshness": {"column": "ts", "max_age": "2d", "warn": "3d"}}, "`warn` has to lie inside"),
        ({"unique": ["id"], "tolerance": {"share": 0.1, "warn": 0.2}}, "`warn` has to lie inside"),
        ({"unique": ["id"], "tolerance": {"share": 0.1, "rows": 2}}, "Give either rows or share"),
        ({"unique": ["id"], "tolerance": {}}, "Give either rows or share"),
        ({"row_count": {"min": 1}, "tolerance": {"rows": 1}}, "Extra inputs are not permitted"),
        ({"usual": {"name": "mean"}}, "Every name but rows needs a column"),
        ({"usual": {"name": "rows", "column": "id"}}, "Every name but rows needs a column"),
        ({"usual": {"name": "rows", "warn": 7}}, "`warn` has to be smaller"),
        ({"usual": {"name": "rows", "builds": 3}}, "greater than or equal to 8"),
    ],
)
def test_a_wrong_definition(check: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        BaseCheck.parse(check)


def test_a_tolerance_counts_rows() -> None:
    # Two columns are null in the second row, which is one broken row.
    nulls = {"not_null": ["mail", "phone"]}
    found = "mail has 1 null, phone has 2 nulls"
    assert judge(nulls) == Verdict("failed", found, 3)
    assert said({**nulls, "tolerance": {"rows": 2}}) == ("passed", f"{found}, in 2 of 4 rows")
    assert said({**nulls, "tolerance": {"rows": 1}}) == ("failed", f"{found}, in 2 of 4 rows, expected at most 1")
    assert said({**nulls, "tolerance": {"share": 0.5}}) == ("passed", f"{found}, in 50% of 4 rows")
    strict = {**nulls, "tolerance": {"share": 0.255}}
    assert said(strict) == ("failed", f"{found}, in 50% of 4 rows, expected at most 25.5%")
    assert judge(strict).value == 0.5
    assert said({"unique": ["id"], "tolerance": {"rows": 1}})[0] == "passed"
    assert said({"accepted_values": {"plan": ["free", "pro"]}, "tolerance": {"share": 0.2}})[0] == "failed"
    assert said({"not_null": ["id"], "tolerance": {"share": 0}}, PEOPLE.clear()) == ("passed", "")


def test_a_check_without_a_tolerance_has_the_result_it_always_had() -> None:
    assert judge({"unique": ["id"]}) == Verdict("failed", "1 row repeats an earlier key", 1)
    assert judge({"accepted_values": {"plan": ["free"]}}) == Verdict("failed", "plan has 2 other values", 2)
    assert judge({"not_null": ["id"]}) == Verdict("passed", "", 0)


@pytest.mark.parametrize(
    ("check", "subject", "expected"),
    [
        ({"row_count": {"min": 2, "warn": {"min": 4}}}, {}, ("passed", "4 rows")),
        ({"row_count": {"min": 2, "warn": {"min": 5}}}, {}, ("warned", "4 rows, expected at least 5")),
        ({"row_count": {"min": 5, "warn": {"min": 6}}}, {}, ("failed", "4 rows, expected at least 6, fails below 5")),
        ({"row_count": {"max": 3, "warn": {"max": 2}}}, {}, ("failed", "4 rows, expected at most 2, fails above 3")),
        # One bound can fail and the other one only warn.
        ({"row_count": {"min": 1, "warn": {"max": 3}}}, {}, ("warned", "4 rows, expected at most 3")),
        (
            {"share": {"expr": "id > 1", "min": 0.5, "warn": {"min": 0.8}}},
            {},
            ("warned", "75% of 4 rows, expected at least 80%"),
        ),
        (
            {"statistic": {"column": "amount", "name": "max", "max": 100, "warn": {"max": 50}}},
            {},
            ("warned", "max of amount is 60, expected at most 50"),
        ),
        (
            {"not_null": ["mail"], "tolerance": {"share": 0.5, "warn": 0}},
            {},
            ("warned", "mail has 1 null, in 25% of 4 rows, expected at most 0%"),
        ),
        (
            {"metric": {"name": "r2", "min": 0.5, "warn": {"min": 0.7}}},
            {"metrics": {"r2": 0.6}},
            ("warned", "r2 is 0.6, expected at least 0.7"),
        ),
        (
            {"metric": {"name": "r2", "min_delta": -0.1, "warn": {"min_delta": 0}}},
            {"metrics": {"r2": 0.6}, "current_metrics": {"r2": 0.65}},
            ("warned", "r2 is 0.6, the current version has 0.65, expected at least 0.65"),
        ),
        (
            {"metric": {"name": "r2", "min": 0.1, "min_delta": -0.1}},
            {"metrics": {"r2": 0.6}, "current_metrics": {"r2": 0.75}},
            ("failed", "r2 is 0.6, the current version has 0.75, expected at least 0.65"),
        ),
    ],
)
def test_two_bounds_in_one_check(check: dict[str, Any], subject: dict[str, Any], expected: tuple[str, str]) -> None:
    assert said(check, **subject) == expected


def test_a_failure_never_looks_like_a_pass() -> None:
    frame = pl.LazyFrame({"x": range(10_000)})
    share = {"expr": "x < 9496", "min": 0.95}
    assert said({"share": share}, frame) == ("failed", "94.96% of 10,000 rows, expected at least 95%")
    # A bound that is reached is no failure, so it needs no more digits.
    assert said({"share": {**share, "expr": "x < 9500"}}, frame) == ("passed", "95% of 10,000 rows")
    nulls = pl.LazyFrame({"x": [None] * 10_001 + [1] * 189_999})
    tolerated = {"not_null": ["x"], "tolerance": {"share": 0.05}}
    assert said(tolerated, nulls)[1].endswith("in 5.0005% of 200,000 rows, expected at most 5%")
    metric = {"name": "r2", "min": 0.75}
    assert said({"metric": metric}, metrics={"r2": 0.749996}) == ("failed", "r2 is 0.749996, expected at least 0.75")
    # A count has no more digits, but the bound has.
    learned = Bounds(min=1380.4).judge(1380, lambda _: "1,380 rows", figure)
    assert learned.detail == "1,380 rows, expected at least 1,380.4"


@pytest.mark.parametrize(
    ("value", "text"),
    [(1380.5, "1,381"), (993.5, "993.5"), (993.25, "993.3"), (0.012345, "0.01235"), (0.00001, "0.00001"),
     (1234567.8, "1,234,568"), (100, "100"), (0, "0"), (-2.5, "-2.5")],
)  # fmt: skip
def test_a_number_is_rounded_as_the_studio_does(value: float, text: str) -> None:
    # The same numbers are in `apps/studio/src/shared/lib/format.test.ts`, because a chart names the bounds as well.
    assert figure(value) == text


def test_an_age_and_a_drift_can_warn_first() -> None:
    old = pl.LazyFrame({"ts": [datetime(2026, 12, 23, 12)]})
    age = {"column": "ts", "max_age": "3d"}
    assert said({"freshness": age}, old) == ("passed", "newest value is 2026-12-23 12:00")
    warned = said({"freshness": {**age, "warn": "2d"}}, old)
    assert warned == ("warned", "newest value is 2026-12-23 12:00, expected at most 2 days before the run date")
    before, after = pl.LazyFrame({"x": range(100)}), pl.LazyFrame({"x": range(10, 110)})
    drift = {"drift": {"against": "previous", "max_psi": 5, "warn": 0.01}}
    assert said(drift, after, references={"previous": before})[0] == "warned"


def test_a_result_keeps_the_bounds_that_counted() -> None:
    rows = judge({"row_count": {"min": 1, "warn": {"min": 2, "max": 9}}})
    assert rows.bounds == Bounds(min=1, warn_min=2, warn_max=9)
    metric = {"metric": {"name": "r2", "min": 0.1, "min_delta": 0}}
    assert judge(metric, metrics={"r2": 0.6}, current_metrics={"r2": 0.5}).bounds == Bounds(min=0.5)


@pytest.mark.parametrize(
    ("check", "label"),
    [
        ({"not_null": ["id"], "tolerance": {"rows": 1}}, 'not_null: ["id"]'),
        ({"statistic": {"column": "x", "name": "quantile", "quantile": 0.9, "max": 1}}, "statistic: 0.9 quantile of x"),
        ({"statistic": {"column": "x", "name": "mean", "max": 1}}, "statistic: mean of x"),
        ({"usual": {"name": "rows", "builds": 9}}, "usual: rows"),
        ({"usual": {"name": "sum", "column": "x"}}, "usual: sum of x"),
        ({"exists_in": {"dataset": "d", "columns": {"a": "b", "c": "d"}}}, "exists_in: a, c in d"),
    ],
)
def test_the_label_stays_when_a_bound_changes(check: dict[str, Any], label: str) -> None:
    # The Studio draws the results with the same label as one line.
    assert BaseCheck.parse(check).label() == label


def test_new_fields_judge_no_old_check_again() -> None:
    old = [
        {"severity": "error", "not_null": ["id"]},
        {"severity": "error", "row_count": {"min": 1, "max": None}},
        {"severity": "error", "share": {"expr": "id > 1", "where": "", "min": 0.5, "max": None}},
        {"severity": "warn", "metric": {"name": "r2", "min": 0.5, "max": None, "min_delta": None}},
        {"severity": "error", "drift": {"against": "previous", "max_psi": 0.2, "columns": []}},
        {"severity": "error", "freshness": {"column": "ts", "max_age": "2d"}},
    ]
    assert [BaseCheck.parse(check).model_dump(mode="json", by_alias=True) for check in old] == old
    result = {"key": "k", "index": 0, "type": "row_count", "label": "", "severity": "error", "status": "passed"}
    assert CheckResult.model_validate(result).bounds == Bounds()


# ------------------------------------------------------------------ what is usual


def builds(*rows: float) -> list[Build]:
    return [Build(rows=int(count), columns={"amount": {"mean": count / 10}}) for count in rows]


STEADY = (100, 102, 98, 101, 99, 103, 97, 100, 100, 104)


def test_a_usual_value_lies_around_the_median() -> None:
    usual = {"usual": {"name": "rows"}}
    known = "the median of the last 10 builds is 100"
    assert said(usual, rows(108), history=builds(*STEADY)) == ("passed", f"108 rows, {known}, expected 91 to 109")
    assert said(usual, rows(110), history=builds(*STEADY)) == ("failed", f"110 rows, {known}, expected at most 109")
    assert said(usual, rows(0), history=builds(*STEADY)) == ("failed", f"0 rows, {known}, expected at least 91")
    mean = judge({"usual": {"name": "mean", "column": "amount"}}, rows(110), history=builds(*STEADY))
    assert (mean.status, mean.bounds.min, mean.bounds.max) == ("passed", pytest.approx(9.1), pytest.approx(10.9))


def test_odd_builds_do_not_change_what_is_usual() -> None:
    usual = {"usual": {"name": "rows"}}
    odd = builds(*STEADY, 0, 5000, 0)
    assert said(usual, rows(5000), history=odd)[0] == "failed"
    assert said(usual, rows(100), history=odd)[0] == "passed"


def test_a_small_change_is_usual_even_if_nothing_ever_changed() -> None:
    same = builds(*[1000] * 10)
    assert said({"usual": {"name": "rows"}}, rows(1010), history=same)[0] == "passed"
    assert said({"usual": {"name": "rows"}}, rows(1011), history=same)[0] == "failed"
    assert said({"usual": {"name": "rows", "min_change": 0}}, rows(1001), history=same)[0] == "failed"


def test_what_is_usual_can_warn_first() -> None:
    usual = {"usual": {"name": "rows", "spread": 6, "warn": 3}}
    known = "the median of the last 10 builds is 100"
    # What is expected is the range without a warning, as in the chart.
    assert said(usual, rows(104), history=builds(*STEADY)) == ("passed", f"104 rows, {known}, expected 95.5 to 104.5")
    assert said(usual, rows(106), history=builds(*STEADY))[0] == "warned"
    failed = said(usual, rows(110), history=builds(*STEADY))
    assert failed == ("failed", f"110 rows, {known}, expected at most 104.5, fails above 109")


def test_a_count_is_never_expected_below_zero() -> None:
    few = judge({"usual": {"name": "rows", "warn": 5}}, rows(4), history=builds(2, 5, 8, 2, 5, 8, 2, 5, 8))
    assert few.bounds == Bounds(min=0, max=23, warn_min=0, warn_max=20)


def test_only_the_last_builds_count_and_too_few_of_them_say_nothing() -> None:
    usual = {"usual": {"name": "rows", "builds": 8}}
    assert said(usual, rows(9), history=builds(*[9] * 7)) == (
        "passed",
        "9 rows, too few builds to compare with yet: 7 of 8",
    )
    assert said(usual, rows(500), history=builds(*STEADY, *[500] * 8))[0] == "passed"
    # A column that is new has no history yet, although the dataset has.
    new = {"usual": {"name": "sum", "column": "amount"}}
    assert said(new, rows(1), history=builds(*STEADY))[1].endswith("compare with yet: 0 of 8")


def rows(count: int) -> pl.LazyFrame:
    return pl.LazyFrame({"amount": [10.5] * count}, schema={"amount": pl.Float64})


def test_a_build_measures_the_same_as_the_check() -> None:
    frame = PEOPLE.drop("amount").with_columns(amount=pl.Series(["1.50", "2.50", None, "6.50"]).cast(pl.Decimal(10, 2)))
    build = Build.of(4, statistics(frame, 4))
    for name in ("min", "max", "mean", "median", "sum", "std", "distinct"):
        check = {"statistic": {"column": "amount", "name": name, "min": 0}}
        assert build.value(name, "amount") == pytest.approx(judge(check, frame).value)
    assert build.value("rows", None) == 4
    assert build.columns["plan"] == {"distinct": 3}


def test_a_build_measures_the_same_as_the_check_without_what_is_no_number() -> None:
    frame = pl.LazyFrame({"x": [1.0, math.nan, 2.0, None, 6.0]})
    build = Build.of(5, statistics(frame, 5))
    for name in ("min", "max", "mean", "median", "sum", "std"):
        check = {"statistic": {"column": "x", "name": name, "min": 0}}
        assert build.value(name, "x") == pytest.approx(judge(check, frame).value)


def test_a_store_remembers_the_last_builds(tmp_path) -> None:
    store = Store(str(tmp_path), "shop")

    def manifest(number: int) -> Manifest:
        output = Output(file="data.parquet", rows=number, size=1, columns=[])
        made = datetime(2026, 1, 1) + timedelta(hours=number)
        return Manifest(node="n", type="query", fingerprint=f"{number}", parts=Parts(), created_at=made, output=output)

    for number in range(KEPT + 5):
        store.history_put("team/change", manifest(number))
    # The same snapshot counts once, however often a build uses it again.
    store.history_put("team/change", manifest(KEPT))
    assert [build.rows for build in store.history_get("team/change", manifest(50), 3)] == [47, 48, 49]
    assert len(store.history_get("team/change", manifest(1000), 1000)) == KEPT
    assert store.history_get("prod", manifest(50), 3) == []
    store.delete(store.folder("n", "49"))
    assert len(store.history_get("team/change", manifest(50), 3)) == 3


# ------------------------------------------------------------------ in a build

FLOW = """\
datasets:
  orders: {connection: files, path: orders.parquet}
  kinds: {connection: files, path: kinds.csv, stored: true}
  named:
    checks:
      - CHECK

transforms:
  name_orders:
    type: query
    inputs: {data: orders}
    outputs: {data: named}
    ops: [{filter: id >= 0}]
"""


def flow(folder: Folder, check: str, extra: str = "") -> None:
    folder.write("flows/main.yaml", FLOW.replace("CHECK", check) + extra)


def orders(folder: Folder, count: int) -> None:
    pl.DataFrame({"id": range(count), "kind": ["a"] * count, "amount": [1.0] * count}).write_parquet(
        folder.root / "data" / "orders.parquet"
    )


def results(folder: Folder, env: str = "dev") -> list[tuple[str, str, str]]:
    """The results that count for the snapshot that the definitions give now."""
    step = folder.plan(env=env).step("name_orders")
    found = folder.local(env).store().checks_get("named", step.fingerprint).values()
    return [(item.status, item.severity, item.detail) for item in found]


def test_a_bound_for_a_warning_lets_the_snapshot_through(folder: Folder) -> None:
    flow(folder, "row_count: {min: 1, warn: {min: 10}}")
    assert folder.build()["name_orders"] == "built"
    assert results(folder) == [("failed", "warn", "4 rows, expected at least 10")]
    assert not folder.plan().work
    flow(folder, "row_count: {min: 6, warn: {min: 10}}")
    assert folder.build()["name_orders"] == "failed"
    assert results(folder)[-1] == ("failed", "error", "4 rows, expected at least 10, fails below 6")
    # A check that only warns does so for both bounds.
    flow(folder, "row_count: {min: 6, warn: {min: 10}}\n        severity: warn")
    assert folder.build()["name_orders"] == "reused"
    assert results(folder)[-1] == ("failed", "warn", "4 rows, expected at least 10, fails below 6")


def test_a_build_is_compared_with_the_ones_before_it(folder: Folder) -> None:
    flow(folder, "not_null: [id]")
    for count in range(100, 109):
        orders(folder, count)
        folder.build()
    # The check is new, and knows the builds from before it was there.
    flow(folder, "usual: {name: rows}")
    assert folder.build()["name_orders"] == "reused"
    detail = "108 rows, the median of the last 8 builds is 103.5, expected 91.5 to 115.5"
    assert results(folder)[-1] == ("passed", "error", detail)
    orders(folder, 500)
    assert folder.build()["name_orders"] == "failed"
    # It is judged once: more builds change nothing about it, and it says nothing about what is usual.
    assert folder.build()["name_orders"] == "failed"
    orders(folder, 501)
    assert folder.build()["name_orders"] == "failed"
    assert "the last 9 builds is 104," in results(folder)[0][2]
    orders(folder, 104)
    assert folder.build()["name_orders"] == "built"
    assert not folder.plan().work


def test_each_environment_has_a_history_of_its_own(folder: Folder) -> None:
    flow(folder, "usual: {name: rows}")
    for count in range(100, 109):
        orders(folder, count)
        folder.build()
    # The snapshot is there, but whether it is usual in this environment nobody has asked yet.
    assert folder.plan(env="prod").step("name_orders").reason == "1 check to run"
    folder.build(env="prod")
    assert "108 rows, too few builds to compare with yet: 0 of 8" in [detail for *_, detail in results(folder, "prod")]


FOUND = "exists_in: {dataset: kinds, columns: {kind: kind}}"


def test_values_exist_in_another_dataset(folder: Folder) -> None:
    flow(folder, FOUND)
    plan = folder.plan()
    # The other dataset comes first, although nothing reads it.
    assert [step.node for step in plan.steps].index("kinds") < [step.node for step in plan.steps].index("name_orders")
    assert plan.step("name_orders").needs == ["kinds"]
    assert folder.build()["name_orders"] == "built"
    # The order without a kind points at nothing.
    assert results(folder) == [("passed", "error", "")]
    assert not folder.plan().work

    pl.DataFrame({"kind": ["a"], "label": ["Apple"]}).write_csv(folder.root / "data/kinds.csv")
    work = {step.node: step.reason for step in folder.plan().work}
    assert work == {"kinds": "source changed", "name_orders": "1 check to run"}
    assert folder.build()["name_orders"] == "failed"
    assert results(folder)[-1] == ("failed", "error", "1 row has no match in kinds")
    flow(folder, f"{FOUND}\n        tolerance: {{share: 0.25}}")
    assert folder.build()["name_orders"] == "reused"
    assert results(folder)[-1] == ("passed", "error", "1 row has no match in kinds, in 25% of 4 rows")


def test_a_check_waits_for_steps_that_are_longer_than_its_own(folder: Folder) -> None:
    chain = """
  shorten: {type: query, inputs: {data: kinds}, outputs: {data: some}, ops: [{limit: 2}]}
  shorten_more: {type: query, inputs: {data: some}, outputs: {data: few}, ops: [{limit: 1}]}
"""
    flow(folder, FOUND.replace("kinds", "few"), chain)
    order = [step.node for step in folder.plan().steps]
    assert order.index("shorten_more") < order.index("name_orders")
    # Order 2 is of the kind that was cut away. Without a wait there would be nothing to compare with.
    assert folder.build()["name_orders"] == "failed"
    assert results(folder) == [("failed", "error", "1 row has no match in few")]


def test_nothing_is_judged_against_a_dataset_that_failed(folder: Folder) -> None:
    flow(folder, FOUND)
    folder.replace("flows/main.yaml", "stored: true}", "stored: true, checks: [{row_count: {min: 9}}]}")
    assert folder.build() == {"orders": "inlined", "kinds": "failed", "name_orders": "skipped"}


def test_a_build_of_one_dataset_brings_the_other_one_along(folder: Folder) -> None:
    flow(folder, FOUND)
    assert folder.build(["named"]) == {"orders": "inlined", "kinds": "built", "name_orders": "built"}
    assert results(folder) == [("passed", "error", "")]
    # With a newer version of the other one, the rows are compared again.
    pl.DataFrame({"kind": ["a"], "label": ["Apple"]}).write_csv(folder.root / "data/kinds.csv")
    assert folder.build(["named"])["name_orders"] == "failed"


def test_without_the_other_dataset_nothing_gets_through(folder: Folder) -> None:
    flow(
        folder,
        FOUND.replace("kinds", "few"),
        """
  shorten: {type: query, enabled: false, inputs: {data: kinds}, outputs: {data: few}, ops: [{limit: 2}]}
""",
    )
    assert folder.build(["named"])["name_orders"] == "failed"
    assert results(folder) == [("failed", "error", "few has no snapshot to compare with")]


@pytest.mark.parametrize(
    ("check", "message"),
    [
        ("exists_in: {dataset: kind, columns: {kind: kind}}", "No dataset kind. Did you mean kinds?"),
        ("exists_in: {dataset: orders, columns: {id: id}}", "orders keeps no snapshot to compare with. "
         "Set `stored: true` on it"),
        ("exists_in: {dataset: named, columns: {id: id}}", "The check compares with another dataset, not with its own"),
        ("exists_in: {dataset: sizes, columns: {id: id}}", "sizes comes from named, so it is built after the check"),
        ("exists_in: {dataset: kinds, columns: {no: kind}}", "Column no not found. Valid columns: id, kind, amount"),
        ("exists_in: {dataset: kinds, columns: {kind: kid}}", "Column kid not found. Did you mean kind?"),
        ("statistic: {column: kind, name: mean, min: 1}", "kind is String, and only numbers have the statistic mean"),
        ("usual: {column: kind, name: sum}", "kind is String, and only numbers have the statistic sum"),
        ("statistic: {column: amunt, name: mean, min: 1}", "Column amunt not found. Did you mean amount?"),
    ],
)  # fmt: skip
def test_the_static_check_of_a_check(folder: Folder, check: str, message: str) -> None:
    sizes = "\n  size: {type: limit, inputs: {data: named}, outputs: {data: sizes}, rows: 1}\n"
    flow(folder, check, sizes)
    found = [(item.message, item.field.rsplit(".", 1)[0]) for item in folder.check().diagnostics]
    assert found in ([(message, "checks.0")], [(message, f"checks.0.{check.split(':')[0]}")])


def test_keys_of_different_types_are_found_without_data(folder: Folder) -> None:
    flow(folder, "exists_in: {dataset: kinds, columns: {id: kind}}")
    assert [item.field for item in folder.check().diagnostics] == ["checks.0.exists_in"]


@pytest.mark.parametrize(
    ("check", "ids"),
    [
        ("statistic: {column: amount, name: min, min: 15}", [1]),
        ("statistic: {column: amount, name: max, max: 25}", [3, 4]),
        ("statistic: {column: amount, name: max, max: 50, warn: {max: 35}}", [4]),
        (FOUND.replace("kinds", "few"), [2]),
        ("share: {expr: amount > 25, min: 0.9}", [1, 2]),
        ("not_null: [kind]\n        tolerance: {rows: 1}", [4]),
    ],
)
def test_the_rows_that_break_a_check(folder: Folder, check: str, ids: list[int]) -> None:
    flow(folder, check)
    folder.replace(
        "flows/main.yaml",
        "  named:\n",
        "  few: {values: {types: {kind: String}, rows: [[a]]}, stored: true}\n  named:\n",
    )
    folder.build()
    frame, _ = preview_read(folder.workspace(), PreviewRequest(node="named", violations=0))
    assert frame["id"].to_list() == ids


# ------------------------------------------------------------------ proposed checks


def test_every_proposed_check_passes_on_the_snapshot_it_comes_from(folder: Folder) -> None:
    count = 120
    pl.DataFrame(
        {
            "day": [DAY - timedelta(days=number % 30) for number in range(count)],
            "name": [f"n{number}" for number in range(count)],
            "customer_id": range(count),
            "plan": [("free", "basic", "pro", None)[number % 4] for number in range(count)],
            "amount": [number % 7 / 2 for number in range(count)],
            "change": [float(number % 7 - 3) for number in range(count)],
        }
    ).write_parquet(folder.root / "data/orders.parquet")
    flow(folder, "row_count: {min: 1}")
    folder.replace("flows/main.yaml", "id >= 0", "customer_id >= 0")
    folder.build()
    local = folder.local()
    manifest = local.store().manifest_get("named", local.current()["named"])
    assert manifest
    found = proposals(manifest)
    assert [(item.title, item.reason) for item in found] == [
        ("customer_id is unique", "A value of its own in each of 120 rows"),
        ("No nulls in day, name, customer_id and 2 more", "No null in 120 rows"),
        ("plan is one of basic, free, pro", "3 distinct values in 120 rows"),
        ("day is at most 1 day old", "The newest value was from 2026-12-26, in the build of 2026-12-26"),
        ("About as many rows as usual", "Learned from the last builds. This one has 120 rows"),
        ("amount is never negative", "The smallest value in 120 rows is 0"),
    ]
    frame = local.store().scan(manifest)
    assert [said(item.check, frame)[0] for item in found] == ["passed"] * len(found)


def test_an_old_or_an_empty_table_proposes_less() -> None:
    old = pl.LazyFrame({"day": [date(2020, 1, 1), date(2020, 1, 2)], "text": ["x", "y"]})
    assert [next(iter(item.check)) for item in proposed(old, 2)] == ["unique", "not_null", "usual"]
    assert proposed(old.clear(), 0) == []


def test_what_names_a_thing_is_no_quantity() -> None:
    frame = pl.LazyFrame(
        {
            "from_station": [100 + number % 24 for number in range(120)],
            "bike_no": [number % 60 for number in range(120)],
            "minutes": [5 + number % 60 for number in range(120)],
        }
    )
    signs = [item.title for item in proposed(frame, 120) if "statistic" in item.check]
    assert signs == ["minutes is never negative"]


def proposed(frame: pl.LazyFrame, count: int) -> list[Proposal]:
    output = Output(file="", rows=count, size=0, columns=statistics(frame, count))
    return proposals(
        Manifest(node="n", type="query", fingerprint="f", parts=Parts(), run_date=DAY.isoformat(), output=output)
    )
