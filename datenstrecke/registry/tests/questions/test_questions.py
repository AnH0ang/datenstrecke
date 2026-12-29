"""What the Studio asks about a version of a model while somebody looks at it."""

from typing import Any

import pytest

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.registry.questions import BaseQuestion

pytestmark = pytest.mark.xdist_group("example")


def ask(folder: Folder, type: str, node: str = "churn_model", **values: Any) -> dict[str, Any]:
    question = {"type": type, "node": node, "fingerprint": folder.local().current()[node], **values}
    return BaseQuestion.parse(question).answer(folder.workspace())


LOYAL = {
    "plan": "pro", "country": "DE", "n_events": 40, "n_purchases": "9", "spend": 400.5, "tenure_days": 900,
    "days_since_seen": 2, "recency_bucket": "(-inf, 7]",
}  # fmt: skip


def test_a_typed_row_is_scored_with_its_reasons(built_example: Folder) -> None:
    answer = ask(built_example, "score", row=LOYAL)
    assert answer["prediction"] is False
    (output,) = answer["outputs"]
    assert output["outcome"] == "True"
    assert output["value"] < 0.2 < output["usual"]
    total = sum(reason["effect"] for reason in answer["reasons"])
    assert output["usual"] + total == pytest.approx(output["value"], abs=0.05)
    assert ask(built_example, "score", row=LOYAL, threshold=0.0001)["prediction"] is True


def test_a_value_that_is_missing_is_empty_and_a_wrong_one_is_named(built_example: Folder) -> None:
    assert ask(built_example, "score", row={"plan": "pro"})["outputs"]
    with pytest.raises(DefinitionError) as caught:
        ask(built_example, "score", row={**LOYAL, "spend": "much"})
    assert (caught.value.field, str(caught.value)) == ("spend", "much is no value for spend, which is Float64")


def test_the_smallest_change_that_flips_a_row(built_example: Folder) -> None:
    answer = ask(built_example, "counterfactual", row=LOYAL, outcome="True", fixed=["plan", "country"])
    assert not answer["already"]
    costs = [len(found["changes"]) for found in answer["found"]]
    assert costs == sorted(costs)
    for found in answer["found"]:
        assert found["value"] >= 0.5
        assert not {change["feature"] for change in found["changes"]} & {"plan", "country"}
        changed = {change["feature"]: change["after"] for change in found["changes"]}
        assert ask(built_example, "score", row={**LOYAL, **changed})["prediction"] is True
    assert ask(built_example, "counterfactual", row=LOYAL, outcome="False") == {"already": True, "found": []}


def test_a_tree_of_the_model(built_example: Folder) -> None:
    answer = ask(built_example, "tree", number=3, depth=2)
    assert (answer["total"], answer["tree"]["number"]) == (200, 3)
    assert len(answer["tree"]["nodes"]) == 7
    with pytest.raises(StepError, match="no tree 201"):
        ask(built_example, "tree", number=200)


def test_the_rows_behind_a_cell(built_example: Folder) -> None:
    local = built_example.local()
    evaluation = local.store().manifest_get("evaluation", local.current()["evaluation"])
    assert evaluation
    assert evaluation.report
    assert evaluation.report.confusion
    answer = ask(built_example, "rows", "evaluation", actual="True", predicted="False", limit=5)
    assert answer["total"] == evaluation.report.confusion["counts"][1][0]
    assert {(row["actual"], row["predicted"]) for row in answer["rows"]} == {(True, False)}
    chances = [row["outputs"][0] for row in answer["rows"]]
    assert chances == sorted(chances)
    assert len(answer["rows"][0]["reasons"]) == 3
    assert "customer_id" in answer["rows"][0]["values"]
    # Another threshold moves rows between the cells.
    assert ask(built_example, "rows", "evaluation", actual="True", predicted="False", threshold=0.9)["total"] > 0


def test_rows_that_are_gone_are_said_to_be(example: Folder) -> None:
    local = example.local()
    local.store().delete(local.store().folder("churn_test", local.current()["churn_test"]))
    with pytest.raises(StepError, match="not there any more"):
        ask(example, "rows", "evaluation")
