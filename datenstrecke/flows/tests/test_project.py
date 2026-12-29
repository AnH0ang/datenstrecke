from datenstrecke.flows.loading import project_load
from datenstrecke.projects.tests.folders import Folder, flow

ORDERS = "orders: {connection: files, path: orders.parquet}\n"
FIT = """\
import polars as pl
from typing import TypedDict

from datenstrecke import Model


class Parts(TypedDict):
    model: Model
    scored: pl.DataFrame


def fit(orders: pl.DataFrame) -> Model: ...


def both(orders: pl.DataFrame, old: Model) -> Parts: ...
"""


def messages(datasets: str = "", transforms: str = "") -> list[tuple[str | None, str, str, int]]:
    return [(item.node, item.field, item.message, item.line) for item in flow(datasets, transforms).diagnostics]


def query(name: str, reads: str, writes: str, ops: str = "[]") -> str:
    return f"{name}: {{type: query, inputs: {{data: {reads}}}, outputs: {{data: {writes}}}, ops: {ops}}}\n"


def test_a_misspelled_op_names_the_field_and_the_line() -> None:
    body = "x:\n  type: query\n  inputs: {data: orders}\n  outputs: {data: big}\n  ops:\n    - fliter: amount > 1\n"
    assert messages(ORDERS, body) == [("x", "ops.0", "Unknown type fliter. Did you mean filter?", 9)]


def test_unknown_fields_are_errors() -> None:
    assert messages("orders: {connection: files, path: a.csv, pat: 1}")[0][:3] == (
        "orders", "pat", "Unknown field pat",
    )  # fmt: skip


def test_a_broken_transform_does_not_hide_the_others() -> None:
    project = flow(ORDERS, "bad: {type: nope}\n" + query("good", "orders", "kept"))
    assert set(project.transforms) == {"good"}
    assert set(project.datasets) == {"orders", "kept"}
    assert set(project.entries) == {"orders", "bad", "good"}


def test_a_second_load_sees_the_files_as_the_first_one_did() -> None:
    files = {
        "datenstrecke.yaml": "version: 2\nproject: shop\n",
        "flows/main.yaml": "datasets: {a: {nope: 1}, b: {}}\ntransforms: {c: {type: nope}}\n",
    }
    first, second = project_load(files), project_load(files)
    assert first.errors
    assert (first.diagnostics, first.datasets, first.entries) == (second.diagnostics, second.datasets, second.entries)


def test_a_dataset_exists_once_an_output_names_it() -> None:
    project = flow(ORDERS, query("keep", "orders", "kept"))
    assert project.diagnostics == []
    assert (project.origins["kept"], project.kinds["kept"]) == (("keep", "data"), "table")
    assert project.stored("kept")
    assert not project.stored("orders")


def test_unknown_input_suggests_a_name() -> None:
    found = messages(ORDERS, query("x", "order", "kept"))
    assert found[0][1:3] == ("inputs.data", "No dataset order. Did you mean orders?")


def test_cycle_is_reported() -> None:
    assert "read each other" in messages(transforms=query("a", "y", "x") + query("b", "x", "y"))[0][2]


def test_ports_and_kinds_are_checked() -> None:
    split = "cut: {type: split, inputs: {data: orders}, outputs: {train: a}, into: {train: 0.8, test: 0.2}}\n"
    score = "score: {type: predict, inputs: {model: orders, rows: a}, outputs: {data: scored}}\n"
    assert {item[2] for item in messages(ORDERS, split + score)} == {
        "The output test has no dataset",
        "orders is a table, but the input model takes a model",
        "A predict transform has no input rows. It takes: model, data",
        "The input data is missing",
    }


def test_one_transform_writes_a_dataset() -> None:
    found = messages(ORDERS, query("a", "orders", "big") + query("b", "orders", "big") + query("big2", "orders", "a"))
    assert [(item[0], item[1], item[2]) for item in found] == [
        ("b", "outputs.data", "big is already written by a"),
        ("big2", "outputs.data", "a is the name of a transform"),
    ]


def test_a_dataset_comes_from_somewhere() -> None:
    assert messages("lonely: {description: Nobody writes me}")[0][2].startswith("Nothing writes lonely")
    assert messages("named: {path: a.csv}")[0][2] == "path needs a connection"


def test_names_are_shared_by_datasets_and_transforms() -> None:
    assert (
        messages(ORDERS, query("orders", "orders", "kept"))[0][2]
        == "The name orders is already used in flows/main.yaml"
    )


def test_fractions_must_sum_to_one() -> None:
    split = "cut: {type: split, inputs: {data: orders}, outputs: {a: x, b: y}, into: {a: 0.8, b: 0.3}}"
    assert messages(ORDERS, split)[0][1:3] == ("into", "The fractions sum to 1.1, not to 1")


def test_checks_need_a_snapshot() -> None:
    found = messages(ORDERS + "kept: {stored: false, checks: [{unique: [id]}]}", query("keep", "orders", "kept"))
    assert found[0][2].startswith("Checks need a snapshot. Remove `stored: false`")
    # A file that is read is scanned in place, so it says how to get a snapshot instead.
    found = messages("orders: {connection: files, path: orders.parquet, checks: [{unique: [id]}]}")
    assert found[0][2].startswith("Checks need a snapshot. Set `stored: true`")
    assert messages("orders: {connection: files, path: orders.parquet, stored: true, checks: [{unique: [id]}]}") == []


def test_only_a_snapshot_has_an_age() -> None:
    [(name, field, message, _)] = messages("orders: {connection: files, path: orders.parquet, max_age: 26h}")
    assert (name, field) == ("orders", "max_age")
    assert message.startswith("Only a snapshot has an age. Set `stored: true`")
    assert messages("orders: {connection: files, path: orders.parquet, stored: true, max_age: 26h}") == []
    assert messages("orders: {connection: files, table: orders, max_age: 26 hours}")[0][1] == "max_age"


def test_only_rows_are_read_through() -> None:
    fit = "fit: {type: python, function: 'steps.fit:fit', inputs: {orders: orders}, outputs: {model: m}}\n"
    project = flow(ORDERS + "m: {stored: false}", fit, {"steps/fit.py": FIT})
    assert [item.message for item in project.diagnostics] == ["A model always keeps a snapshot. Remove `stored: false`"]
    assert project.stored("m")


def test_a_join_reads_an_input_by_its_port() -> None:
    join = "[{join: {with: kinds, on: [kind]}}]"
    found = messages(ORDERS, query("label", "orders", "named", join))
    assert found == [("label", "ops.0.join.with", "No input kinds. Name it in inputs to read it here", 4)]
    wired = "label: {type: query, inputs: {data: orders, kinds: orders}, outputs: {data: named}, ops: " + join + "}"
    assert messages(ORDERS, wired) == []


def test_what_accumulates_is_not_read() -> None:
    datasets = ORDERS + "log: {connection: files, path: log.csv, mode: append}"
    found = messages(datasets, query("write", "orders", "log") + query("read", "log", "again"))
    assert "holds one build and cannot be read" in found[0][2]


def test_a_function_that_trains_is_told_from_a_step_without_an_import() -> None:
    code = """\
import polars as pl
from sklearn.base import BaseEstimator


def fit(rows: pl.DataFrame, truth: pl.Series, *, depth: int = 4) -> BaseEstimator: ...


def scale(values: pl.Series) -> pl.Series: ...
"""
    functions = flow(files={"steps/fit.py": code}).functions
    assert set(functions) == {"steps.fit:fit"}
    fit = functions["steps.fit:fit"]
    assert (fit.trains, fit.labels, fit.inputs, fit.ports) == (True, "truth", {"rows": "eager"}, {"model": "model"})


def test_a_python_function_says_its_ports_without_an_import() -> None:
    body = """\
fit: {type: python, function: 'steps.fit:fit', inputs: {orders: orders}, outputs: {model: first}}
both:
  type: python
  function: steps.fit:both
  inputs: {orders: orders, old: first}
  outputs: {model: second, scored: s}
use: {type: predict, inputs: {model: second, data: s}, outputs: {data: scores}}
wrong: {type: python, function: 'steps.fit:fit', inputs: {orders: first}, outputs: {data: nope}}
"""
    project = flow(ORDERS, body, {"steps/fit.py": FIT})
    assert {name: project.kinds[name] for name in ("first", "second", "s")} == {
        "first": "model", "second": "model", "s": "table",
    }  # fmt: skip
    assert {item.message for item in project.diagnostics} == {
        "first is a model, but the input orders takes a table",
        "A python transform has no output data. It gives: model",
        "The output model has no dataset",
    }


def test_the_graph_follows_inputs_and_outputs() -> None:
    ops = "[{join: {with: other, on: [id]}}]"
    join = f"c: {{type: query, inputs: {{data: orders, other: b}}, outputs: {{data: joined}}, ops: {ops}}}"
    project = flow(ORDERS, query("keep", "orders", "b") + join)
    assert project.edges == {"orders": [], "keep": ["orders"], "c": ["orders", "keep"]}
    assert project.order.index("keep") < project.order.index("c")
    assert project.descendants("orders") == {"keep", "b", "c", "joined"}
    assert project.ancestors("joined") == {"c", "b", "keep", "orders"}


def test_the_old_format_says_what_changed() -> None:
    project = project_load({"datenstrecke.yaml": "version: 1\nproject: shop\n", "flows/main.yaml": "nodes: {}\n"})
    assert [item.message for item in project.diagnostics] == [
        "Format version 1 is not supported. Version 2 has `datasets` and `transforms` in the place of `nodes`",
        "Format version 2 has `datasets` and `transforms` in the place of `nodes`",
    ]


def test_a_note_beside_nothing_is_only_a_warning() -> None:
    text = "transforms: {}\nnotes:\n  why: {text: Weeks start on Monday, near: ordres}\n"
    project = flow(ORDERS, files={"flows/other.yaml": text})
    assert not project.errors
    assert project.notes["flows/other.yaml"]["why"].color == "yellow"
    assert [(item.severity, item.line, item.message) for item in project.diagnostics] == [
        ("warning", 3, "The note stands beside ordres, which does not exist. Did you mean orders?")
    ]


def test_a_place_that_cannot_work_is_found_before_a_build(folder: Folder) -> None:
    text = "transforms:\n  copy: {type: sync, inputs: {data: orders}, outputs: {data: out}}\ndatasets:\n"
    source = "  orders: {connection: files, path: orders.parquet, file_column: file}\n"
    folder.write("flows/main.yaml", f"{text}{source}  out: {{connection: files, path: out, format: delta}}\n")
    assert folder.check().diagnostics == []
    assert folder.check().schemas["out"]["file"] == "String"
    folder.replace("flows/main.yaml", "format: delta", "format: delta, mode: merge, keys: [nr]")
    [item] = folder.check().diagnostics
    assert (item.message, item.field) == ("Column nr not found. Valid columns: id, kind, amount, file", "keys")
    folder.replace("flows/main.yaml", "path: orders.parquet", "table: orders")
    assert "file_column needs a path" in folder.project().diagnostics[0].message
