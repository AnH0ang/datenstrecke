"""Ops as transforms of their own: they give what a query with the same op gives."""

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from datenstrecke.ops import BaseOp
from datenstrecke.projects.tests.folders import Folder, flow
from datenstrecke.steps.inline import inline_describe
from datenstrecke.transforms import BaseTransform
from datenstrecke.transforms.base_single import BaseSingleTransform

SINGLES = {name: kind for name, kind in BaseTransform.registry.items() if issubclass(kind, BaseSingleTransform)}
SOURCES = """\
datasets:
  orders: {connection: files, path: orders.parquet}
  kinds: {connection: files, path: kinds.csv}
  days: {values: {types: {day: Date, amount: Int64}, rows: [[2026-01-30, 1], [2026-02-02, 4]]}}
transforms:
"""
CASES = {
    "filter": ("where: amount > 15", "filter: amount > 15"),
    "sort": ("order: [amount DESC]", "sort: [amount DESC]"),
    "top": ("rows: 1, by: [kind], order: [amount DESC]", "top: {rows: 1, by: [kind], order: [amount DESC]}"),
    "limit": ("rows: 2", "limit: 2"),
    "sample": ("rows: 2, seed: 3", "sample: {rows: 2, seed: 3}"),
    "unique": ("by: [kind], count: copies", "unique: {by: [kind], count: copies}"),
    "group_by": ("by: [kind], agg: {total: SUM(amount)}", "group_by: {by: [kind], agg: {total: SUM(amount)}}"),
    "window": (
        "by: [kind], order: [id], add: {n: {function: row_number}}",
        "window: {by: [kind], order: [id], add: {n: {function: row_number}}}",
    ),
    "pivot": (
        "on: kind, on_columns: [a], index: [id], values: amount",
        "pivot: {on: kind, on_columns: [a], index: [id], values: amount}",
    ),
    "unpivot": (
        "on: [amount], index: [id], value_name: spent",
        "unpivot: {on: [amount], index: [id], value_name: spent}",
    ),
    "transpose": ("names: kind, columns: [a], into: field", "transpose: {names: kind, columns: [a], into: field}"),
    "join": ("on: [kind], how: left", "join: {with: other, on: [kind], how: left}"),
    "join_fuzzy": (
        "on: kind, to: label, threshold: 0.1",
        "join_fuzzy: {with: other, on: kind, to: label, threshold: 0.1}",
    ),
    "compare_rows": ("keep: both", "compare_rows: {with: other, keep: both}"),
    "resample": (
        "column: day, every: day, values: {amount: {aggregate: sum, fill: linear}}",
        "resample: {column: day, every: day, values: {amount: {aggregate: sum, fill: linear}}}",
    ),
}
READS = {"compare_rows": "data: orders, other: orders", "resample": "data: days, other: kinds"}
"""What the ones read that need other tables than most."""


def written(kind: str, settings: str, outputs: str = "data: found") -> str:
    inputs = READS.get(kind, "data: orders, other: kinds")
    if "other" not in SINGLES[kind].takes:
        inputs = inputs.split(",")[0]
    return f"{SOURCES}  alone: {{type: {kind}, inputs: {{{inputs}}}, outputs: {{{outputs}}}, {settings}}}\n"


def test_every_single_op_is_named_like_the_op_and_has_its_settings() -> None:
    assert set(SINGLES) <= set(BaseOp.registry)
    for name, kind in SINGLES.items():
        own = set(kind.model_fields) - set(BaseTransform.model_fields)
        spec = BaseOp.registry[name].model_fields[name].annotation
        if name not in ("filter", "sort", "limit"):
            ports = {"with_", "unmatched", "unmatched_with"}
            assert own == set(spec.model_fields) - ports, name


@pytest.mark.parametrize("kind", CASES)
def test_a_single_op_gives_what_the_query_gives(folder: Folder, kind: str) -> None:
    settings, op = CASES[kind]
    wires = f"inputs: {{{READS.get(kind, 'data: orders, other: kinds')}}}, outputs: {{data: wanted}}"
    folder.write("flows/main.yaml", written(kind, settings) + f"  steps: {{type: query, {wires}, ops: [{{{op}}}]}}\n")
    checked = folder.check()
    assert checked.diagnostics == []
    assert checked.schemas["found"] == checked.schemas["wanted"]
    folder.build()
    found, wanted = (folder.frame(name).collect() for name in ("found", "wanted"))
    assert found.height
    assert_frame_equal(found, wanted, check_row_order=kind != "group_by")


def test_rows_that_are_left_out_are_written_once_they_have_a_dataset(folder: Folder) -> None:
    folder.write("flows/main.yaml", written("join", "on: [kind]", "data: found, unmatched: lost"))
    assert folder.check().diagnostics == []
    folder.build()
    assert folder.frame("lost").collect()["id"].to_list() == [4]
    folder.write("flows/main.yaml", written("filter", "where: amount > 15", "data: found, rest: small"))
    folder.build()
    assert folder.frame("small").collect()["id"].to_list() == [1]


def test_append_takes_any_number_of_inputs(folder: Folder) -> None:
    text = SOURCES + "  alone: {type: concat, inputs: {data: orders, a: orders, b: orders}, outputs: {data: found}}\n"
    folder.write("flows/main.yaml", text)
    assert folder.check().diagnostics == []
    folder.build()
    assert folder.frame("found").collect().height == 12
    folder.replace("flows/main.yaml", ", a: orders, b: orders", "")
    assert [item.message for item in folder.check().diagnostics] == [
        "Name another input, whose rows are appended to the ones of data"
    ]


@pytest.mark.parametrize(
    ("kind", "settings", "outputs", "expected"),
    [
        ("group_by", "by: [kind], agg: {n: COUNT(*), s: SUM(nope)}", "data: x", ("agg.s", "Column nope not found")),
        ("filter", "where: nope > 1", "data: x", ("where", "Column nope not found")),
        ("sort", "order: [nope]", "data: x", ("order", "Column nope not found")),
        ("filter", "where: id > 1", "data: x, extra: y", ("outputs.extra", "It gives: data, rest")),
        ("top", "rows: 1, order: []", "data: x", ("order", "order is empty")),
        ("compare_rows", "keep: both", "data: x, other: y", ("outputs.other", "It gives: data")),
        ("join", "where: [{column: nope, is: less, to: label}]", "data: x", ("", "Column nope not found")),
        ("join", "where: [{column: id, is: less, to: lable}]", "data: x", ("", "Did you mean label")),
        ("join", "how: full, where: [{column: id, is: less, to: label}]", "data: x", ("", "and not with full")),
    ],
)
def test_errors_land_on_their_field(
    folder: Folder, kind: str, settings: str, outputs: str, expected: tuple[str, str]
) -> None:
    folder.write("flows/main.yaml", written(kind, settings, outputs))
    [found] = folder.check().diagnostics
    assert found.field == expected[0]
    assert expected[1] in found.message


def test_the_second_table_of_a_join_is_missing() -> None:
    text = "alone: {type: join, inputs: {data: orders}, outputs: {data: found}, on: [kind]}"
    project = flow("orders: {connection: files, path: orders.parquet}", text)
    assert [item.message for item in project.diagnostics] == ["The input other is missing"]


def test_the_code_of_a_single_op_is_a_step(folder: Folder) -> None:
    folder.write("flows/main.yaml", written("join", "on: [kind]", "data: found, unmatched_other: idle"))
    workspace = folder.workspace()
    code = workspace.project.transforms["alone"].export("alone", workspace.context)
    step = inline_describe(code)
    assert step
    assert (set(step.inputs), set(step.outputs)) == ({"data", "other"}, {"data", "unmatched_other"})
    space: dict = {}
    exec(code, space)
    found = space["alone"](folder.frame("orders"), folder.frame("kinds"))
    assert isinstance(found["data"], pl.LazyFrame)
    assert found["data"].collect().height == 3
