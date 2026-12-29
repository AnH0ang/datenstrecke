"""What the Studio asks about a version of a model while somebody looks at it."""

from datetime import date
from typing import Any

import pytest

from datenstrecke.context import Context
from datenstrecke.errand import Errand
from datenstrecke.errors import DefinitionError, StepError
from datenstrecke.learning.model import Model
from datenstrecke.questions import BaseQuestion
from tests.conftest import Folder
from tests.learning.samples import CUSTOMERS, leaves, level, value

EXAMPLE = pytest.mark.xdist_group("example")
CONTEXT = Context(date(2026, 12, 26), "dev")
LOYAL = {
    "plan": "pro", "country": "DE", "n_events": 40, "n_purchases": "9", "spend": 400.5, "tenure_days": 900,
    "days_since_seen": 2, "recency_bucket": "(-inf, 7]",
}  # fmt: skip


def answer(model: Model, type: str, **values: Any) -> dict[str, Any]:
    """The answer of a model that learned from `CUSTOMERS`. The rows are the same."""
    errand = Errand("question", {"type": type, **values}, CONTEXT, {"data": CUSTOMERS.lazy()}, {"model": model})
    return BaseQuestion.parse(errand.settings).answer(errand)


def ask(folder: Folder, type: str, **values: Any) -> dict[str, Any]:
    """The answer of the churn model. The rows are the ones that were held back to measure it."""
    frames = {"data": folder.frame("churn_test").lazy()} if type == "rows" else {}
    errand = Errand("question", {"type": type, **values}, CONTEXT, frames, {"model": folder.model("churn_model")})
    return BaseQuestion.parse(errand.settings).answer(errand)


@EXAMPLE
def test_a_typed_row_is_scored_with_its_reasons(built_example: Folder) -> None:
    found = ask(built_example, "score", row=LOYAL)
    assert found["prediction"] is False
    [output] = found["outputs"]
    assert output["outcome"] == "True"
    assert output["value"] < 0.2 < output["usual"]
    total = sum(reason["effect"] for reason in found["reasons"])
    assert output["usual"] + total == pytest.approx(output["value"], abs=0.05)
    assert ask(built_example, "score", row=LOYAL, threshold=0.0001)["prediction"] is True


@EXAMPLE
def test_a_value_that_is_missing_is_empty_and_a_wrong_one_is_named(built_example: Folder) -> None:
    assert ask(built_example, "score", row={"plan": "pro"})["outputs"]
    with pytest.raises(DefinitionError) as caught:
        ask(built_example, "score", row={**LOYAL, "spend": "much"})
    assert (caught.value.field, str(caught.value)) == ("spend", "much is no value for spend, which is Float64")


@EXAMPLE
def test_the_smallest_change_that_flips_a_row(built_example: Folder) -> None:
    found = ask(built_example, "counterfactual", row=LOYAL, outcome="True", fixed=["plan", "country"])
    assert not found["already"]
    assert found["found"]
    counts = [len(item["changes"]) for item in found["found"]]
    assert counts == sorted(counts)
    for item in found["found"]:
        assert item["value"] >= 0.5
        assert not {change["feature"] for change in item["changes"]} & {"plan", "country"}
        changed = {change["feature"]: change["after"] for change in item["changes"]}
        assert ask(built_example, "score", row={**LOYAL, **changed})["prediction"] is True
    assert ask(built_example, "counterfactual", row=LOYAL, outcome="False") == {"already": True, "found": []}


@EXAMPLE
def test_a_tree_of_the_model(built_example: Folder) -> None:
    found = ask(built_example, "tree", number=3, depth=2)
    assert (found["total"], found["tree"]["number"]) == (200, 3)
    assert len(found["tree"]["nodes"]) == 7
    with pytest.raises(StepError, match="no tree 201"):
        ask(built_example, "tree", number=200)


@EXAMPLE
def test_the_rows_behind_a_cell(built_example: Folder) -> None:
    confusion = built_example.manifest("evaluation")["report"]["confusion"]
    found = ask(built_example, "rows", actual="True", predicted="False", limit=5)
    assert found["total"] == confusion["counts"][1][0]
    assert {(row["actual"], row["predicted"]) for row in found["rows"]} == {(True, False)}
    chances = [row["outputs"][0] for row in found["rows"]]
    assert chances == sorted(chances)
    assert len(found["rows"][0]["reasons"]) == 3
    assert "customer_id" in found["rows"][0]["values"]
    # Another threshold moves rows between the cells.
    assert ask(built_example, "rows", actual="True", predicted="False", threshold=0.9)["total"] > 0


@EXAMPLE
def test_the_example_learns_something(built_example: Folder) -> None:
    assert built_example.manifest("evaluation")["metrics"]["roc_auc"] > 0.75
    assert built_example.frame("churn_scores")["probability"].is_between(0, 1).all()


def test_the_smallest_change_of_a_number() -> None:
    row = {"spend": 10.0, "age": 30, "plan": "pro", "noise": 1.0}
    found = answer(value(), "counterfactual", row=row, min=200, fixed=["age"], count=1)["found"]
    [change] = found[0]["changes"]
    assert (change["feature"], change["before"]) == ("spend", 10)
    assert found[0]["value"] == pytest.approx(200, abs=5)
    assert answer(value(), "counterfactual", row=row, max=200)["already"]
    with pytest.raises(ValueError, match="Say what is wanted"):
        answer(value(), "counterfactual", row=row)
    with pytest.raises(DefinitionError, match="The model never predicts gone"):
        answer(leaves(), "counterfactual", row=row, outcome="gone")


def test_the_worst_predictions_come_first() -> None:
    rows = answer(value(), "rows", limit=3)
    assert (rows["total"], len(rows["rows"]), rows["outcomes"]) == (400, 3, [""])
    several = answer(level(), "rows", actual="low", limit=200)
    assert several["outcomes"] == ["low", "mid", "top"]
    assert {row["values"]["level"] for row in several["rows"]} == {"low"}


def test_a_model_without_trees_has_none_to_show() -> None:
    assert answer(value(), "tree") == {"tree": None, "total": 0}


def test_a_model_without_a_sample_gives_no_reasons() -> None:
    model = leaves()
    bare = Model(model.estimator, model.features, model.target, schema=model.schema)
    row = {"spend": 10.0, "age": 30, "plan": "pro", "noise": 1.0}
    found = answer(bare, "score", row=row)
    assert (found["reasons"], found["outputs"][0]["usual"]) == ([], None)
    with pytest.raises(StepError, match="Train the model again"):
        answer(bare, "counterfactual", row=row, outcome="False")
