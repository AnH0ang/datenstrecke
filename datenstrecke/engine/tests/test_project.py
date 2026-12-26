from datenstrecke.engine.tests.conftest import flow

SOURCE = "orders: {type: source, connection: files, path: orders.parquet}\n"


def messages(nodes: str) -> list[tuple[str | None, str, str, int]]:
    return [(item.node, item.field, item.message, item.line) for item in flow(nodes).diagnostics]


def test_a_misspelled_op_names_the_field_and_the_line() -> None:
    found = messages(SOURCE + "x:\n  type: query\n  input: orders\n  ops:\n    - fliter: amount > 1\n")
    assert found == [("x", "ops.0", "Unknown type fliter. Did you mean filter?", 7)]


def test_unknown_fields_are_errors() -> None:
    assert messages("orders: {type: source, connection: files, path: a.csv, pat: 1}")[0][:3] == (
        "orders", "pat", "Unknown field pat",
    )  # fmt: skip


def test_a_broken_node_does_not_hide_the_others() -> None:
    project = flow(SOURCE + "bad: {type: nope}\ngood: {type: query, input: orders, ops: []}\n")
    assert set(project.nodes) == {"orders", "good"}
    assert set(project.locations) == {"orders", "bad", "good"}


def test_unknown_reference_suggests_a_name() -> None:
    assert "Did you mean orders?" in messages(SOURCE + "x: {type: query, input: order, ops: []}")[0][2]


def test_cycle_is_reported() -> None:
    found = messages("a: {type: query, input: b, ops: []}\nb: {type: query, input: a, ops: []}\n")
    assert "read each other" in found[0][2]


def test_wrong_kind_and_wrong_output() -> None:
    split = "parts: {type: split, input: orders, into: {train: 0.8, test: 0.2}}\n"
    found = messages(SOURCE + split + "s: {type: predict, model: orders, input: parts}\n")
    assert {item[2] for item in found} == {
        "orders gives a dataset, but a model is needed here",
        "No output parts. Use parts.train, parts.test",
    }


def test_fractions_must_sum_to_one() -> None:
    found = messages(SOURCE + "parts: {type: split, input: orders, into: {a: 0.8, b: 0.3}}")
    assert found[0][1:3] == ("into", "The fractions sum to 1.1, not to 1")


def test_checks_need_a_stored_output() -> None:
    node = "x: {type: query, input: orders, ops: [], materialize: false, checks: [{unique: [id]}]}"
    assert "stored output" in messages(SOURCE + node)[0][2]


def test_edges_follow_joins() -> None:
    project = flow(SOURCE + "b: {type: query, input: orders, ops: []}\n"
                   "c: {type: query, input: orders, ops: [{join: {with: b, on: [id]}}]}\n")  # fmt: skip
    assert project.edges["c"] == ["orders", "b"]
    assert project.descendants("orders") == {"b", "c"}
    assert project.ancestors(["c"]) == {"orders", "b", "c"}
