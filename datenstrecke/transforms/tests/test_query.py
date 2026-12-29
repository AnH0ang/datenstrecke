"""Query transforms with several outputs, and with columns that only the data can tell."""

import polars as pl
import pytest

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.flows.preview import preview_read
from datenstrecke.projects.tests.folders import DAY, Folder, flow
from datenstrecke.runs.payload import PreviewRequest
from datenstrecke.steps.inline import inline_describe

SORT_ORDERS = """\
datasets:
  orders: {connection: files, path: orders.parquet}
  kinds: {connection: files, path: kinds.csv}
transforms:
  sort_orders:
    type: query
    inputs: {data: orders, kinds: kinds}
    outputs: {data: large, small: small_orders, lost: orders_lost, idle: kinds_idle}
    ops:
      - filter: {where: amount > 15, rest: small}
      - join: {with: kinds, on: [kind], unmatched: lost, unmatched_with: idle}
"""
PIVOT = """\
datasets:
  orders: {connection: files, path: orders.parquet}
transforms:
  widen:
    type: query
    inputs: {data: orders}
    outputs: {data: wide}
    ops:
      - drop_nulls: [kind]
      - pivot: {on: kind, index: [id], values: amount}
      - rename: {a: apples}
  count_apples:
    type: query
    inputs: {data: wide}
    outputs: {data: apples}
    ops:
      - filter: apples > 5
"""


def test_every_output_gets_its_rows(folder: Folder) -> None:
    folder.write("flows/main.yaml", SORT_ORDERS)
    checked = folder.check()
    assert checked.diagnostics == []
    assert list(checked.schemas["large"]) == ["id", "kind", "amount", "label"]
    assert list(checked.schemas["orders_lost"]) == ["id", "kind", "amount"]
    assert list(checked.schemas["kinds_idle"]) == ["kind", "label"]
    assert folder.build()["sort_orders"] == "built"
    found = {name: folder.frame(name).collect() for name in ("large", "small_orders", "orders_lost", "kinds_idle")}
    assert found["large"]["id"].to_list() == [2, 3]
    assert found["small_orders"]["id"].to_list() == [1]
    assert found["orders_lost"]["id"].to_list() == [4]
    assert found["kinds_idle"].is_empty()


def test_the_code_of_several_outputs_is_a_step(folder: Folder) -> None:
    folder.write("flows/main.yaml", SORT_ORDERS)
    workspace = folder.workspace()
    code = workspace.project.transforms["sort_orders"].export("sort_orders", workspace.context)
    step = inline_describe(code)
    assert step
    assert set(step.outputs) == {"data", "small", "lost", "idle"}
    space: dict = {}
    exec(code, space)
    found = space["sort_orders"](*(folder.frame(name) for name in ("orders", "kinds")))
    assert found["lost"].collect()["id"].to_list() == [4]
    assert found["data"].collect().equals(folder.frame("large").collect())


def test_the_code_of_a_statement_is_a_step(folder: Folder) -> None:
    query = r"SELECT id FROM o WHERE REGEXP_LIKE(kind, '\ba\b')"
    pick = f"  pick:\n    type: sql\n    inputs: {{o: orders}}\n    outputs: {{data: found}}\n    query: {query}\n"
    orders = "datasets:\n  orders: {connection: files, path: orders.parquet}\n"
    folder.write("flows/main.yaml", f"{orders}transforms:\n{pick}")
    workspace = folder.workspace()
    space: dict = {}
    exec(workspace.project.transforms["pick"].export("pick", workspace.context), space)
    assert space["pick"](folder.frame("orders")).collect()["id"].to_list() == [1, 3]


def test_an_output_is_written_once() -> None:
    project = flow(
        "orders: {connection: files, path: orders.parquet}",
        """
        sort:
          type: query
          inputs: {data: orders}
          outputs: {data: large, rest: small}
          ops:
            - filter: {where: amount > 1, rest: rest}
            - filter: {where: amount > 2, rest: rest}
            - filter: {where: amount > 3, rest: data}
        """.replace("\n        ", "\n"),
    )
    assert [(item.field, item.message) for item in project.diagnostics] == [
        ("ops.1.filter", "The output rest is already written. Choose another name"),
        ("ops.2.filter", "The output data is already written. Choose another name"),
    ]


def test_an_output_without_a_dataset_is_reported() -> None:
    ops = "[{filter: {where: x > 1, rest: small}}]"
    text = f"sort: {{type: query, inputs: {{data: orders}}, outputs: {{data: large}}, ops: {ops}}}"
    project = flow("orders: {connection: files, path: orders.parquet}", text)
    assert [item.message for item in project.diagnostics] == ["The output small has no dataset"]


def test_columns_from_the_data_are_known_after_a_build(folder: Folder) -> None:
    folder.write("flows/main.yaml", PIVOT)
    before = folder.check()
    assert before.diagnostics == []
    assert "wide" not in before.schemas
    assert [list(stage) for stage in before.ops["widen"]] == [["id", "kind", "amount"]] * 2
    folder.build(["wide"])
    after = folder.check()
    assert list(after.schemas["wide"]) == ["id", "apples", "b"]
    assert after.ops["count_apples"]
    folder.build(["apples"])
    assert folder.frame("apples").collect()["id"].to_list() == [1, 3]


def test_an_error_before_the_data_is_read_is_found_all_the_same(folder: Folder) -> None:
    folder.write("flows/main.yaml", PIVOT.replace("on: kind", "on: kid"))
    assert [item.field for item in folder.check().diagnostics] == ["ops.1.pivot"]


def test_a_condition_with_an_error_is_shown_on_its_line(folder: Folder) -> None:
    case = "- case: {into: c, when: [{if: id > 1, then: a}, {if: idd > 1, then: b}]}"
    folder.write(
        "flows/main.yaml", PIVOT.replace("- rename: {a: apples}", "- limit: 1").replace("- drop_nulls: [kind]", case)
    )
    assert [item.field for item in folder.check().diagnostics][:1] == ["ops.0.case.when.1.if"]


def test_what_comes_before_an_unfinished_op_can_be_seen(folder: Folder) -> None:
    unfinished = "- map_values: {column: kind, to: {}}"
    folder.write("flows/main.yaml", PIVOT.replace("- pivot: {on: kind, index: [id], values: amount}", unfinished))
    checked = folder.check()
    assert [item.field for item in checked.diagnostics if item.node == "widen"] == ["ops.1.map_values.to"]
    assert [list(stage) for stage in checked.ops["widen"]] == [["id", "kind", "amount"]] * 2
    rows, _ = preview_read(folder.workspace(), PreviewRequest(node="widen", ops=1))
    assert rows["id"].to_list() == [1, 2, 3]
    for ops in (2, None):
        with pytest.raises(DefinitionError, match="to is empty"):
            preview_read(folder.workspace(), PreviewRequest(node="widen", ops=ops))
    assert "widen" not in folder.project().transforms
    with pytest.raises(DefinitionError, match="No dataset"):
        folder.plan(["wide"])


def test_the_most_frequent_values_of_a_column(folder: Folder) -> None:
    folder.write("flows/main.yaml", PIVOT)
    request = PreviewRequest(node="widen", ops=0, column="kind", rows=2)
    found, answer = preview_read(folder.workspace(DAY), request)
    assert answer.rows == 2
    assert found.to_dict(as_series=False) == {"value": ["a", None], "count": [2, 1]}
    assert found.schema["value"] == pl.String


def test_a_disabled_step_leaves_its_outputs_empty(folder: Folder) -> None:
    folder.write("flows/main.yaml", SORT_ORDERS)
    folder.build()
    text = SORT_ORDERS.replace("rest: small}", "rest: small}\n        enabled: false")
    folder.write(
        "flows/main.yaml", text.replace("unmatched_with: idle}", "unmatched_with: idle}\n        enabled: false")
    )
    assert folder.check().diagnostics == []
    assert folder.build()["sort_orders"] == "built"
    found = {name: folder.frame(name).collect() for name in ("large", "small_orders", "orders_lost", "kinds_idle")}
    assert [frame.height for frame in found.values()] == [4, 0, 0, 0]
    assert found["small_orders"].schema == found["large"].schema
    assert found["kinds_idle"].columns == ["kind", "label"]
    workspace = folder.workspace()
    code = workspace.project.transforms["sort_orders"].export("sort_orders", workspace.context)
    assert "others['idle'] = kinds.clear()" in code.replace('"', "'")
    assert "lf.join" not in code
