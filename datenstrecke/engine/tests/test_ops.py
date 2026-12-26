from datetime import date

import polars as pl
import pytest
from polars.testing import assert_frame_equal
from pydantic import ValidationError

from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import member_adapter
from datenstrecke.engine.ops import Op

CONTEXT = Context(run_date=date(2026, 12, 26))
LEFT = pl.LazyFrame({"k": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9]})
RIGHT = pl.LazyFrame({"k": ["a", "c"], "w": [10, 20], "t": [0, 6]})
OP = member_adapter(Op)

# Polars promises no row order for these.
UNORDERED = {"group_by", "unpivot"}

CASES = [
    ({"select": ["v", "k"]}, {"v": [1, None, 3], "k": ["a", "b", "a"]}),
    ({"drop": ["t", "v"]}, {"k": ["a", "b", "a"]}),
    ({"rename": {"k": "key"}}, {"key": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9]}),
    ({"filter": "v > 1"}, {"k": ["a"], "v": [3], "t": [9]}),
    ({"with_columns": {"v": "v + 1", "w": "v * 2"}},
     {"k": ["a", "b", "a"], "v": [2, None, 4], "t": [1, 5, 9], "w": [2, None, 6]}),
    ({"sort": ["v DESC NULLS LAST"]}, {"k": ["a", "a", "b"], "v": [3, 1, None], "t": [9, 1, 5]}),
    ({"unique": {"by": ["k"]}}, {"k": ["a", "b"], "v": [1, None], "t": [1, 5]}),
    ({"drop_nulls": ["v"]}, {"k": ["a", "a"], "v": [1, 3], "t": [1, 9]}),
    ({"fill_null": {"columns": ["v"], "value": 0}}, {"k": ["a", "b", "a"], "v": [1, 0, 3], "t": [1, 5, 9]}),
    ({"fill_null": {"columns": ["v"], "strategy": "forward"}}, {"k": ["a", "b", "a"], "v": [1, 1, 3], "t": [1, 5, 9]}),
    ({"limit": 1}, {"k": ["a"], "v": [1], "t": [1]}),
    ({"group_by": {"by": ["k"], "agg": {"n": "COUNT(*)", "s": "SUM(v)"}}}, {"k": ["a", "b"], "n": [2, 1], "s": [4, None]}),  # noqa: E501
    ({"join": {"with": "r", "on": ["k"], "how": "left"}},
     {"k": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9], "w": [10, None, 10], "t_right": [0, None, 0]}),
    ({"join": {"with": "r", "on": ["k"], "how": "anti"}}, {"k": ["b"], "v": [None], "t": [5]}),
    ({"join_asof": {"with": "r", "on": "t"}},
     {"k": ["a", "b", "a"], "v": [1, None, 3], "t": [1, 5, 9], "k_right": ["a", "a", "c"], "w": [10, 10, 20]}),
    ({"concat": {"with": ["r"], "how": "diagonal"}},
     {"k": ["a", "b", "a", "a", "c"], "v": [1, None, 3, None, None], "t": [1, 5, 9, 0, 6],
      "w": [None, None, None, 10, 20]}),
    ({"unpivot": {"on": ["v", "t"], "index": ["k"]}},
     {"k": ["a", "b", "a"] * 2, "variable": ["v"] * 3 + ["t"] * 3, "value": [1, None, 3, 1, 5, 9]}),
    ({"pivot": {"on": "k", "on_columns": ["a", "b"], "index": ["t"], "values": "v"}},
     {"t": [1, 5, 9], "a": [1, None, 3], "b": pl.Series([None, None, None], dtype=pl.Int64)}),
]  # fmt: skip


@pytest.mark.parametrize(("definition", "expected"), CASES, ids=[next(iter(case[0])) for case in CASES])
def test_op(definition: dict, expected: dict) -> None:
    op = OP.validate_python(definition)
    found = op.apply(LEFT, {"r": RIGHT}, CONTEXT).collect()
    assert_frame_equal(found, pl.DataFrame(expected), check_row_order=op.tag() not in UNORDERED, check_dtypes=False)


@pytest.mark.parametrize(("definition", "expected"), CASES, ids=[next(iter(case[0])) for case in CASES])
def test_exported_code_gives_the_same_rows(definition: dict, expected: dict) -> None:
    op = OP.validate_python(definition)
    applied = op.apply(LEFT, {"r": RIGHT}, CONTEXT).collect()
    exported = eval(f"lf.{op.export(CONTEXT)}", {"lf": LEFT, "r": RIGHT, "pl": pl}).collect()
    assert_frame_equal(applied, exported, check_row_order=op.tag() not in UNORDERED)


def test_cast_and_explode() -> None:
    cast = OP.validate_python({"cast": {"v": "Float64"}}).apply(LEFT, {}, CONTEXT)
    assert cast.collect_schema()["v"] == pl.Float64
    lists = pl.LazyFrame({"x": [[1, 2], [3]]})
    assert OP.validate_python({"explode": ["x"]}).apply(lists, {}, CONTEXT).collect().height == 3


@pytest.mark.parametrize(
    "definition",
    [
        {"fill_null": {"columns": ["v"]}},
        {"cast": {"v": "Int65"}},
        {"cast": {"v": "__import__('os')"}},
        {"filter": "v", "drop": ["v"]},
        {},
    ],
)
def test_bad_definitions(definition: dict) -> None:
    with pytest.raises(ValidationError):
        OP.validate_python(definition)


def test_every_op_has_a_case() -> None:
    assert {next(iter(case[0])) for case in CASES} | {"cast", "explode"} == set(Op.registry)
