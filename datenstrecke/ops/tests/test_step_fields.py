"""What may stand beside an op: a switch, a comment, a colour and a group."""

from datenstrecke.projects.tests.folders import Folder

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


def test_a_disabled_step_is_left_out_and_keeps_its_place(folder: Folder) -> None:
    text = FLOW.replace("amount > 10\n", "nothing > 10\n        enabled: false\n") + "      - drop: [id]\n"
    folder.write("flows/main.yaml", text)
    checked = folder.check()
    assert checked.diagnostics == []
    assert [len(schema) for schema in checked.ops["prepare"]] == [3, 3, 4, 3]
    assert folder.frame("prepared").collect().height == 4


def test_an_error_is_shown_at_its_step_after_a_disabled_one(folder: Folder) -> None:
    text = FLOW.replace("amount > 10\n", "amount > 10\n        enabled: false\n").replace("amount * 2", "amuont * 2")
    folder.write("flows/main.yaml", text)
    assert [item.field for item in folder.check().diagnostics] == ["ops.1.with_columns.double"]


def test_a_disabled_join_needs_no_input(folder: Folder) -> None:
    join = "      - join: {with: nowhere, on: [id]}\n"
    folder.write("flows/main.yaml", FLOW + join)
    assert [item.field for item in folder.check().diagnostics] == ["ops.2.join.with"]
    folder.write("flows/main.yaml", f"{FLOW}{join}        enabled: false\n")
    assert folder.check().diagnostics == []


def test_only_what_changes_the_rows_rebuilds(folder: Folder) -> None:
    folder.write("flows/main.yaml", FLOW)
    assert folder.build()["prepare"] == "built"
    beside = "amount > 10\n        comment: Small orders are tests.\n        color: green\n        group: clean\n"
    folder.replace("flows/main.yaml", "amount > 10\n", beside)
    assert not folder.plan().work
    # A step that is added and left out changes nothing. One that is switched off does, and on again fits the old build.
    folder.write("flows/main.yaml", FLOW + "      - limit: 1\n        enabled: false\n")
    assert not folder.plan().work
    folder.write("flows/main.yaml", FLOW.replace("amount > 10\n", "amount > 10\n        enabled: false\n"))
    assert folder.plan().step("prepare").reason == "definition changed"
    folder.write("flows/main.yaml", FLOW)
    assert not folder.plan().work


def test_the_code_has_the_comments_and_no_disabled_step(folder: Folder) -> None:
    beside = "amount > 10\n        comment: |\n          Small orders\n          are tests.\n"
    text = FLOW.replace("amount > 10\n", beside) + "      - limit: 1\n        enabled: false\n"
    folder.write("flows/main.yaml", text)
    workspace = folder.workspace()
    code = workspace.project.transforms["prepare"].export("prepare", workspace.context)
    assert (
        '    # Small orders\n    # are tests.\n    lf = lf.sql("SELECT * FROM self WHERE amount > 10")'
        in code.replace("'", '"')
    )
    assert "limit" not in code
