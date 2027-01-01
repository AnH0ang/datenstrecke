"""A model while it is in use: what it scores, what came true later, and what else can be asked about it."""

import io
import shutil
from datetime import UTC, datetime
from typing import Any

import polars as pl
import pytest
from sklearn.linear_model import LinearRegression

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.learning.answers import Answers
from datenstrecke.learning.interval import Interval
from datenstrecke.learning.metrics import metrics_measure
from datenstrecke.learning.model import Model
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.registry.questions import BaseQuestion
from datenstrecke.snapshots.store import Store
from datenstrecke.transforms.evaluate import Evaluate

pytestmark = pytest.mark.xdist_group("monitoring")

FLOW = """\
datasets:
  known: {connection: files, path: known.parquet, stored: true}
  today: {connection: files, path: today.parquet, stored: true}
  judged: {connection: files, path: judged.parquet, stored: true}
  scores:
    checks:
      - drift: {against: chance, max_psi: 0.5, columns: [spend, plan]}
        severity: warn
  quality:
    checks:
      - metric: {name: accuracy, min: 0.6, warn: {min: 0.9}}

transforms:
  fit:
    type: train
    inputs: {data: known}
    outputs: {model: chance}
    rebuild: explicit
    target: leaves
    features: [spend, plan]
    estimator: sklearn.linear_model.LogisticRegression
  fit_tree:
    type: train
    inputs: {data: known}
    outputs: {model: tree}
    rebuild: explicit
    target: leaves
    features: [spend, plan, seen]
    estimator: sklearn.tree.DecisionTreeClassifier
    params: {max_depth: 3}
  fit_spend:
    type: train
    inputs: {data: known}
    outputs: {model: amount}
    rebuild: explicit
    target: spend
    features: [seen]
    estimator: sklearn.linear_model.LinearRegression
  score:
    type: predict
    inputs: {model: chance, data: today}
    outputs: {data: scores}
  check_later:
    type: evaluate
    inputs: {model: chance, data: judged}
    outputs: {evaluation: quality}
    recorded: true
    explain: false
  hold_out:
    type: evaluate
    inputs: {model: chance, data: judged}
    outputs: {evaluation: held_out}
"""


def people(count: int = 400, shift: float = 0) -> pl.DataFrame:
    """Whoever spends little leaves."""
    rows = pl.DataFrame({"id": range(count), "spend": [float(place * 37 % 100) for place in range(count)]})
    return rows.with_columns(
        pl.col("spend") + shift,
        plan=pl.Series(["free", "pro"] * (count // 2)),
        seen=pl.Series([place % 9 for place in range(count)]),
        leaves=pl.col("spend") < 40,
    )


@pytest.fixture(scope="module")
def watched(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """Three models, and what one of them says about rows that were not like this when it learned."""
    folder = Folder(tmp_path_factory.mktemp("watched") / "shop")
    folder.write("datenstrecke.yaml", "version: 2\nproject: shop\n")
    folder.write("connections.yaml", "files: {type: local, root: data}\n")
    folder.write("flows/main.yaml", FLOW)
    (folder.root / "data").mkdir()
    people().write_parquet(folder.root / "data/known.parquet")
    people(shift=45).drop("leaves").write_parquet(folder.root / "data/today.parquet")
    said = people(200).with_columns(
        probability=pl.when(pl.col("spend") < 40).then(0.8).otherwise(0.3),
        # The first ten were said to be something else than the probability says, by a rule after the model.
        prediction=pl.when(pl.col("id") < 10).then(True).otherwise(pl.col("spend") < 40),
    )
    said.write_parquet(folder.root / "data/judged.parquet")
    assert set(folder.build(["fit", "fit_tree", "fit_spend", "score", "check_later", "hold_out"]).values()) == {"built"}
    return folder


def ask(folder: Folder, type: str, node: str, **values: Any) -> dict[str, Any]:
    question = {"type": type, "node": node, "fingerprint": folder.local().current()[node], **values}
    return BaseQuestion.parse(question).answer(folder.workspace())


def version(folder: Folder, node: str) -> dict[str, str]:
    return {"node": node, "fingerprint": folder.local().current()[node]}


def test_recorded_predictions_are_measured_as_they_were_said(watched: Folder) -> None:
    (record,) = watched.local().store().history_list("dev", "quality")
    wrong = people(200).filter(pl.col("id") < 10, pl.col("spend") >= 40).height
    assert record.metrics["accuracy"] == pytest.approx(1 - wrong / 200)
    assert (record.judged, record.versions, record.status) == (200, {"chance": "1"}, "passed")
    assert "log_loss" in record.minimized
    (check,) = record.checks
    assert (check.about, check.bounds.min, check.bounds.warn_min) == ("accuracy", 0.6, 0.9)
    # The rows behind a cell come from the same predictions.
    answer = ask(watched, "rows", "quality", actual="False", predicted="True")
    assert answer["total"] == wrong
    assert {row["outputs"][0] for row in answer["rows"]} == {0.3}
    # With a threshold, the probability decides and not what a rule made of it.
    assert ask(watched, "rows", "quality", actual="False", predicted="True", threshold=0.5)["total"] == 0


def test_a_row_without_a_prediction_was_not_judged(watched: Folder, tmp_path: Any) -> None:
    folder = copy(watched, tmp_path)
    rows = pl.read_parquet(folder.root / "data/judged.parquet")
    lost = rows.with_columns(pl.when(pl.col("id") >= 50).then("probability"))
    lost.write_parquet(folder.root / "data/judged.parquet")
    folder.build(["check_later"])
    assert [record.judged for record in folder.local().store().history_list("dev", "quality")] == [200, 150]
    assert ask(folder, "rows", "quality")["total"] == 150


def test_predictions_from_before_the_model_gave_a_range() -> None:
    truth = [float(place) for place in range(200)]
    rows = pl.DataFrame({"x": truth, "y": truth, "prediction": [value + 1 for value in truth]})
    estimator: Any = LinearRegression().fit(rows.select("x").to_numpy(), truth)
    interval = Interval.learn(0.9, rows["y"].to_numpy(), rows["prediction"].to_numpy())
    model = Model(estimator, ["x"], "y", interval=interval)
    assert set(metrics_measure(Answers.read(model, rows))) == {"rmse", "mae", "r2"}
    # Only the newest rows have one, and it holds the truth in half of them.
    ranges = rows.with_columns(
        prediction_low=pl.when(pl.col("x") >= 100).then("y"),
        prediction_high=pl.when(pl.col("x") >= 100).then(pl.col("y") - (pl.col("x") >= 150).cast(pl.Float64)),
    )
    found = metrics_measure(Answers.read(model, ranges))
    assert (found["mae"], found["interval_coverage"]) == (pytest.approx(1), 0.5)


def test_recorded_needs_the_columns_of_a_prediction(watched: Folder, tmp_path: Any) -> None:
    folder = copy(watched, tmp_path)
    folder.replace("flows/main.yaml", "data: judged}", "data: known}")
    (found,) = folder.check().diagnostics
    assert (found.field, found.message.split(". ")[0]) == ("recorded", "The input brings no predictions along")


def test_a_new_field_makes_no_evaluation_stale() -> None:
    wiring = {"type": "evaluate", "inputs": {"model": "m", "data": "d"}, "outputs": {"evaluation": "e"}}
    assert "recorded" not in Evaluate.model_validate(wiring).definition()
    assert Evaluate.model_validate({**wiring, "recorded": True}).definition()["recorded"]


def test_the_history_knows_the_version_and_the_drift_of_every_column(watched: Folder) -> None:
    (record,) = watched.local().store().history_list("dev", "scores")
    assert (record.status, record.versions) == ("warned", {"chance": "1"})
    (check,) = record.checks
    assert (check.about, [(item.name, item.status) for item in check.columns]) == (
        "chance", [("spend", "failed"), ("plan", "passed")],
    )  # fmt: skip
    assert record.averages["probability"] < 0.2
    assert ([item.name for item in record.drift("chance")], record.drift("tree")) == (["spend", "plan"], [])


def test_a_history_from_before_still_loads(tmp_path: Any) -> None:
    store = Store(str(tmp_path), "shop")
    old = f"{store.history_folder('dev')}/scores/20260102T030405000000-f0.json"
    store.write(old, b'{"rows": 3, "columns": {"x": {"mean": 2.5}}}')
    (record,) = store.history_list("dev", "scores")
    assert (record.rows, record.status, record.metrics, record.checks) == (3, "passed", {}, [])
    assert (record.fingerprint, record.built_at) == ("f0", datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC))


def test_the_drift_of_a_build_with_its_bars(watched: Folder) -> None:
    answer = ask(watched, "drift", "scores", model="chance")
    assert (answer["version"], answer["checked"], answer["rows"]) == ("1", True, {"before": 400, "after": 400})
    spend, plan = answer["columns"]
    assert (spend["name"], spend["status"], spend["max"], spend["kind"]) == ("spend", "failed", 0.5, "number")
    assert (plan["value"], [bar["label"] for bar in plan["bars"]]) == (0, ["free", "pro"])
    assert (spend["feature"], spend["judged"]) == (True, True)
    # The estimator weighs plan_free and plan_pro, which are one feature.
    assert spend["importance"] > 0.8 > plan["importance"]
    assert spend["importance"] + plan["importance"] == pytest.approx(1, abs=0.01)
    # No evaluation was named, so the model is asked about the rows that it learned from.
    predictions = answer["predictions"]
    assert (predictions["source"], predictions["learned"], predictions["rows"]) == ("known", True, 400)
    (chance,) = predictions["columns"]
    assert (chance["name"], chance["status"]) == ("probability", "failed")


def test_the_drift_of_predictions_is_measured_on_rows_that_the_model_did_not_learn_from(watched: Folder) -> None:
    current = watched.local().current()
    answer = ask(watched, "drift", "scores", model="chance", evaluation=["quality", current["quality"]])
    assert (answer["predictions"]["source"], answer["predictions"]["rows"]) == ("judged", 200)
    held_out = ask(watched, "drift", "scores", model="chance", evaluation=["held_out", current["held_out"]])
    assert [item["importance"] for item in held_out["columns"]] == [
        pytest.approx(1, abs=0.05),
        pytest.approx(0, abs=0.05),
    ]
    # A dataset without a check is compared with the usual bounds.
    other = ask(watched, "drift", "judged", model="tree")
    assert (other["checked"], {item["max"] for item in other["columns"]}) == (False, {0.2})
    assert [item["name"] for item in other["columns"]] == ["spend", "plan", "seen"]


def test_different_models_on_the_same_rows(watched: Folder) -> None:
    versions = [version(watched, "chance"), version(watched, "tree")]
    answer = ask(watched, "compare", "quality", versions=versions)
    assert (answer["source"], answer["rows"]) == ("judged", 200)
    chance, tree = answer["models"]
    # The rows bring predictions along that are partly wrong, but the models are asked again.
    assert tree["metrics"]["accuracy"] == chance["metrics"]["accuracy"] == 1
    assert tree["metrics"]["log_loss"] < chance["metrics"]["log_loss"]
    assert "log_loss" in tree["minimized"]
    assert {"roc", "density"} <= tree["curves"]["True"].keys()
    with pytest.raises(StepError, match="amount predicts spend, and chance leaves"):
        ask(watched, "compare", "quality", versions=[versions[0], version(watched, "amount")])


def test_two_regressions_share_the_axis_of_their_errors(watched: Folder) -> None:
    same = version(watched, "amount")
    first, second = ask(watched, "compare", "quality", versions=[same, same])["models"]
    assert first["curves"] == second["curves"]
    assert sum(share for _, share in first["curves"][""]["residual_density"]) == pytest.approx(1)


def test_two_features_at_once(watched: Folder) -> None:
    pair = ask(watched, "together", "chance", features=["spend", "plan"])
    across, up = pair["values"]
    assert (len(across), up) == (10, ["free", "pro"])
    lines = pair["average"]["True"]
    assert (len(lines), len(lines[0])) == (2, 10)
    assert lines[0][0] > 0.8 > 0.2 > lines[0][-1]
    with pytest.raises(DefinitionError, match="two different"):
        ask(watched, "together", "chance", features=["spend", "spend"])
    with pytest.raises(DefinitionError, match="seen is no feature"):
        ask(watched, "together", "chance", features=["spend", "seen"])


def score(folder: Folder, content: bytes, ending: str) -> pl.DataFrame:
    store = folder.local().store()
    file, into = f"{store.root}/.server/in", f"{store.root}/.server/out"
    store.write(file, content)
    ask(folder, "score_file", "chance", file=file, ending=ending, into=into)
    return pl.read_parquet(store.read(into) or b"")


def test_a_file_is_scored(watched: Folder) -> None:
    rows = people(20).select("id", "plan", "spend")
    parquet, sheet = io.BytesIO(), io.BytesIO()
    rows.write_parquet(parquet)
    rows.with_columns(pl.col("spend").cast(pl.Int64)).write_excel(sheet)
    found = [
        score(watched, rows.write_csv(separator=";").encode(), "csv"),
        score(watched, rows.write_csv(separator=";", decimal_comma=True).encode("cp1252"), "csv"),
        score(watched, sheet.getvalue(), "xlsx"),
        score(watched, parquet.getvalue(), "parquet"),
    ]
    assert found[0].columns == ["id", "plan", "spend", "prediction", "probability"]
    assert found[0]["prediction"].to_list() == people(20)["leaves"].to_list()
    assert all(item["probability"].to_list() == found[0]["probability"].to_list() for item in found)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("plan\nfree\n", "needs the columns spend, which are not in the file"),
        ("plan,spend\nfree,1\nfree,much\n", "much is no value for spend, which is Float64"),
        ("", "The file cannot be read"),
    ],
)
def test_a_file_that_cannot_be_scored_says_why(watched: Folder, content: str, message: str) -> None:
    with pytest.raises(StepError, match=message):
        score(watched, content.encode(), "csv")


def copy(folder: Folder, into: Any) -> Folder:
    shutil.copytree(folder.root, into / "shop")
    return Folder(into / "shop")
