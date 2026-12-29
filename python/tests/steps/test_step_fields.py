"""What may stand beside an op: a switch, a comment, a colour and a group."""

from tests.conftest import Folder

FLOW = """\
datasets:
  orders: {connection: files, path: orders.parquet}
transforms:
  prepare:
    type: query
    inputs: {data: orders}
    outputs: {data: prepared}
    ops:
      - filter: amount > 10
      - with_columns: {double: amount * 2}
"""


def test_a_disabled_step_is_left_out_and_keeps_its_place(shop: Folder) -> None:
    text = FLOW.replace("amount > 10\n", "nothing > 10\n        enabled: false\n") + "      - drop: [id]\n"
    shop.write("flows/main.yaml", text)
    checked = shop.check()
    assert checked["diagnostics"] == []
    assert [len(schema) for schema in checked["ops"]["prepare"]] == [3, 3, 4, 3]
    shop.build()
    assert shop.frame("prepared").height == 4


def test_an_error_is_shown_at_its_step_after_a_disabled_one(shop: Folder) -> None:
    text = FLOW.replace("amount > 10\n", "amount > 10\n        enabled: false\n").replace("amount * 2", "amuont * 2")
    shop.write("flows/main.yaml", text)
    assert [field for field, _ in shop.problems()] == ["ops.1.with_columns.double"]


def test_a_join_needs_its_input(shop: Folder) -> None:
    shop.write("flows/main.yaml", FLOW + "      - join: {with: nowhere, on: [id]}\n")
    assert [field for field, _ in shop.problems()] == ["ops.2.join.with"]


def test_a_disabled_join_needs_no_input(shop: Folder) -> None:
    shop.write("flows/main.yaml", FLOW + "      - join: {with: nowhere, on: [id]}\n        enabled: false\n")
    assert shop.problems() == []


def test_only_what_changes_the_rows_rebuilds(shop: Folder) -> None:
    shop.write("flows/main.yaml", FLOW)
    assert shop.statuses()["prepare"] == "built"
    beside = "amount > 10\n        comment: Small orders are tests.\n        color: green\n        group: clean\n"
    shop.replace("flows/main.yaml", "amount > 10\n", beside)
    assert shop.reasons()["prepare"][0] == "reuse"
    # A step that is added and left out changes nothing. One that is switched off does, and on again fits the old build.
    shop.write("flows/main.yaml", FLOW + "      - limit: 1\n        enabled: false\n")
    assert shop.reasons()["prepare"][0] == "reuse"
    shop.write("flows/main.yaml", FLOW.replace("amount > 10\n", "amount > 10\n        enabled: false\n"))
    assert shop.reasons()["prepare"] == ("build", "definition changed")
    shop.write("flows/main.yaml", FLOW)
    assert shop.reasons()["prepare"][0] == "reuse"


def test_the_code_has_the_comments_and_no_disabled_step(shop: Folder) -> None:
    beside = "amount > 10\n        comment: |\n          Small orders\n          are tests.\n"
    text = FLOW.replace("amount > 10\n", beside) + "      - limit: 1\n        enabled: false\n"
    shop.write("flows/main.yaml", text)
    code = shop.export("prepare")
    assert "    # Small orders\n    # are tests.\n    lf = lf.filter(" in code
    assert "limit" not in code
