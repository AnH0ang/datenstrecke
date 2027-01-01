"""How single features become numbers: settings per column, dates, texts, categories and the choice of columns."""

import pickle
import random
from datetime import date, datetime, timedelta
from itertools import pairwise
from typing import Any

import numpy as np
import polars as pl
import pytest

from datenstrecke.checks import BaseCheck, Subject
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.expressions import Context
from datenstrecke.learning.answers import Answers
from datenstrecke.learning.columns import Preparation, columns_of, matrix
from datenstrecke.learning.counterfactuals import Search
from datenstrecke.learning.effects import dependence_compute, effects_compute
from datenstrecke.learning.estimators import estimator_defaults
from datenstrecke.learning.fitting import recipe_fit
from datenstrecke.learning.importance import importance_compute, importance_permuted
from datenstrecke.learning.inputs import inputs_describe
from datenstrecke.learning.judge import Judge
from datenstrecke.learning.metrics import metrics_measure
from datenstrecke.learning.model import Model
from datenstrecke.learning.preparation import Preparer, Tools
from datenstrecke.learning.prepared import feature_of
from datenstrecke.learning.reasons import reasons_give
from datenstrecke.learning.recipe import Member, Recipe
from datenstrecke.learning.trees import tree_read
from datenstrecke.projects.tests.folders import DAY, Folder, train
from datenstrecke.registry.questions import BaseQuestion
from datenstrecke.transforms.train import Train

FEATURES = ["size", "plan", "day", "at", "note", "code"]
EVERYTHING = {
    "size": {"missing": "mean", "flag": True, "scale": "robust"},
    "plan": {"encode": "target"},
    "note": {"kind": "text", "words": 20},
    "code": {"kind": "category"},
}
LINEAR = "sklearn.linear_model.LogisticRegression"
TREE = "sklearn.tree.DecisionTreeClassifier"
BOOSTERS = {
    "lightgbm.LGBMClassifier": {"n_estimators": 40, "n_jobs": 1},
    "xgboost.XGBClassifier": {"n_estimators": 40, "n_jobs": 1},
    "catboost.CatBoostClassifier": {"iterations": 40, "thread_count": 1},
}


def rows_make(count: int = 600, seed: int = 0) -> pl.DataFrame:
    """The answer depends on a number, a category, the month, a word and a code. Every column has gaps."""
    chance = random.Random(seed)
    plans = {"free": 2.0, "basic": 0.0, "pro": -2.0, "gold": -3.0, "trial": 1.5}
    rows = []
    for _ in range(count):
        size, plan = chance.gauss(0, 1), chance.choice([*plans])
        day = date(2025, 1, 1) + timedelta(days=chance.randrange(500))
        words = chance.sample(["late", "broken", "fine", "great", "slow"], 2)
        code = chance.randrange(1, 6)
        score = size + plans[plan] + 2 * (day.month in (11, 12, 1)) + 2 * ("late" in words) + (code == 3) - 1
        rows.append(
            {
                "size": size if chance.random() > 0.1 else None,
                "plan": plan if chance.random() > 0.05 else None,
                "day": day if chance.random() > 0.05 else None,
                "at": datetime(2025, 1, 1) + timedelta(hours=chance.randrange(9000)),
                "note": f"{' '.join(words)}, number {chance.random()}" if chance.random() > 0.05 else None,
                "code": code,
                "ok": score > 0,
                "amount": score,
                "level": "low" if score < -1 else "mid" if score < 1.5 else "high",
            }
        )
    return pl.DataFrame(rows, schema_overrides={"day": pl.Date})


ROWS, NEW = rows_make(), rows_make(200, seed=1)


def fitted(
    path: str = LINEAR, target: str = "ok", rows: pl.DataFrame = ROWS, features: list[str] = FEATURES, **more: Any
) -> Model:
    pytest.importorskip(path.split(".")[0])
    params = more.pop("params", BOOSTERS.get(path, {}))
    member = Member(name="one", estimator=path, params=params, fixed=estimator_defaults(path, 0))
    recipe = Recipe.model_validate({"target": target, "features": features, "members": [member], **more})
    estimator = recipe_fit(recipe, rows, "regression" if target == "amount" else "classification")
    schema = {name: str(rows.schema[name]) for name in features}
    return Model(estimator, features, target, schema=schema, recipe=recipe, sample=rows.head(100))


def score(model: Model, rows: pl.DataFrame = NEW) -> float:
    metrics = metrics_measure(Answers.of(model, rows))
    return metrics["r2" if model.task == "regression" else "roc_auc"]


def names(model: Model) -> list[str]:
    estimator = model.estimator
    return [str(name) for name in estimator[:-1].get_feature_names_out()]


def prepared(rows: pl.DataFrame, name: str, *, scaled: bool = False, **way: Any) -> tuple[list[str], np.ndarray]:
    """One column as the estimator gets it."""
    from sklearn.compose import ColumnTransformer

    columns = columns_of([name], rows.schema, {name: Preparation(**way)} if way else {})
    preparer = Preparer(Tools(), matrix(rows, [name]), package="sklearn", scaled=scaled, classes=True, seed=0)
    made = ColumnTransformer(preparer.steps(columns), verbose_feature_names_out=False)
    table = made.fit_transform(matrix(rows, [name]), rows["ok"].to_numpy() if "ok" in rows.columns else None)
    return [str(item) for item in made.get_feature_names_out()], table


@pytest.mark.parametrize(
    ("way", "expected"),
    [
        ({}, [1, 2, 2, 10, 2]),
        ({"missing": "mean"}, [1, 2, 3.75, 10, 2]),
        ({"missing": "most_frequent"}, [1, 2, 2, 10, 2]),
        ({"missing": "constant", "fill": -1}, [1, 2, -1, 10, 2]),
        ({"scale": "min_max"}, [0, 1 / 9, 1 / 9, 1, 1 / 9]),
        ({"scale": "none"}, [1, 2, 2, 10, 2]),
    ],
)
def test_a_gap_and_the_scale_of_a_number(way: dict[str, Any], expected: list[float]) -> None:
    found = prepared(pl.DataFrame({"x": [1, 2, None, 10, 2]}), "x", **way)
    assert found[0] == ["x"]
    np.testing.assert_allclose(found[1][:, 0], expected)


def test_the_usual_scale_depends_on_the_algorithm() -> None:
    rows = pl.DataFrame({"x": [1.0, 2.0, 3.0]})
    assert prepared(rows, "x", scaled=True)[1].mean() == pytest.approx(0)
    assert prepared(rows, "x", scaled=True, scale="none")[1][:, 0].tolist() == [1, 2, 3]


def test_a_gap_can_be_a_feature() -> None:
    rows = pl.DataFrame({"x": [1.0, None, float("nan"), 4.0], "day": [date(2026, 1, 1), None, None, date(2026, 1, 3)]})
    found, table = prepared(rows, "x", flag=True)
    assert (found, table[:, 1].tolist()) == (["x", "x (missing)"], [0, 1, 1, 0])
    found, table = prepared(rows, "day", flag=True, parts=["day"])
    assert (found, table.tolist()) == (["day (day)", "day (missing)"], [[1, 0], [2, 1], [2, 1], [3, 0]])


def test_encodings_of_a_category() -> None:
    rows = pl.DataFrame({"plan": ["b", "a", "b", None], "ok": [True, False, True, False]})
    assert prepared(rows, "plan")[0] == ["plan_a", "plan_b", "plan_None"]
    assert prepared(rows, "plan", encode="ordinal")[1][:, 0].tolist() == [1, 0, 1, 2]
    assert prepared(rows, "plan", encode="frequency")[1][:, 0].tolist() == [0.5, 0.25, 0.5, 0.25]
    filled = prepared(rows, "plan", encode="frequency", missing="most_frequent")
    assert filled[1][:, 0].tolist() == [0.75, 0.25, 0.75, 0.75]
    constant = prepared(rows, "plan", missing="constant", fill="none")
    assert constant[0] == ["plan_a", "plan_b", "plan_none"]
    # What an algorithm cannot take as it is gets a column per value.
    assert prepared(rows, "plan", encode="native")[0] == ["plan_a", "plan_b", "plan_None"]


@pytest.mark.parametrize("encode", ["one_hot", "ordinal", "frequency", "target"])
def test_a_category_that_is_new_or_missing_is_no_error(encode: str) -> None:
    rows = ROWS.with_columns(pl.col("plan").fill_null("free"), pl.col("code").cast(pl.Float32))
    ways = {name: {"kind": "category", "encode": encode} for name in ("plan", "code")}
    model = fitted(rows=rows, features=["plan", "code"], prepare=ways)
    odd = pl.DataFrame({"plan": ["platinum", None], "code": [99, None]})
    assert model.predict(odd)["probability"].is_between(0, 1).all()


def test_parts_and_cycles_of_a_date() -> None:
    rows = pl.DataFrame({"at": [datetime(2026, 12, 28, 18, 30), datetime(2027, 1, 3, 6)]})
    parts = ["year", "quarter", "month", "week", "day", "day_of_year", "weekday", "weekend", "hour", "minute"]
    found, table = prepared(rows, "at", parts=parts)
    assert found == [f"at ({part.replace('_', ' ')})" for part in parts]
    assert table.tolist() == [[2026, 4, 12, 53, 28, 362, 1, 0, 18, 30], [2027, 1, 1, 53, 3, 3, 7, 1, 6, 0]]
    found, table = prepared(rows, "at", cycles=["month", "hour"])
    assert found == ["at (month sine)", "at (month cosine)", "at (hour sine)", "at (hour cosine)"]
    np.testing.assert_allclose(table, [[0, 1, -1, 0], [0.5, 0.75**0.5, 1, 0]], atol=1e-9)


def test_the_usual_parts_depend_on_the_type_and_the_algorithm() -> None:
    rows = pl.DataFrame({"at": [datetime(2026, 12, 28, 18)], "day": [date(2026, 12, 28)]})
    assert prepared(rows, "day")[0] == ["day (year)", "day (month)", "day (day)", "day (weekday)"]
    assert prepared(rows, "at")[0][-1] == "at (hour)"
    cyclic = prepared(rows, "at", scaled=True)[0]
    assert cyclic[:3] == ["at (year)", "at (month sine)", "at (month cosine)"]
    assert len(cyclic) == 7


def test_a_time_zone_keeps_the_time_that_people_read() -> None:
    summer = pl.Series("at", [datetime(2026, 7, 1, 8)]).dt.replace_time_zone("Europe/Berlin")
    assert prepared(pl.DataFrame([summer]), "at", parts=["hour"])[1].tolist() == [[8]]
    odd = pl.DataFrame([summer.alias('the "first" day?')])
    assert prepared(odd, 'the "first" day?', parts=["hour"])[0] == ['the "first" day? (hour)']


def test_words_of_a_text() -> None:
    rows = pl.DataFrame({"no{t}e": ["late and broken", "Late", None, "fine"]})
    found, table = prepared(rows, "no{t}e", kind="text", words=2)
    assert found == ["no{t}e (and)", "no{t}e (late)"]
    assert (table[:, 1] > 0).tolist() == [True, True, False, False]
    assert table[1, 1] > table[0, 1]


@pytest.mark.parametrize("path", [LINEAR, TREE, *BOOSTERS])
def test_every_kind_of_feature_helps(path: str) -> None:
    model = fitted(path, prepare=EVERYTHING, **({"params": {"max_depth": 6}} if path == TREE else {}))
    whole = score(model)
    assert whole > (0.8 if path == TREE else 0.9)
    losses = {item.feature: item.loss for item in importance_permuted(model, NEW, Judge("roc_auc"))}
    assert min(losses[name] for name in ("size", "plan", "note")) > 0.01
    assert losses["day"] > 0
    # Whoever loads the model needs scikit-learn and Polars, and nothing of this package.
    stored = pickle.dumps(model.estimator)
    assert b"datenstrecke" not in stored
    assert pickle.loads(stored).predict(model.matrix(NEW)).tolist() == model.labels(NEW).tolist()


@pytest.mark.parametrize("path", BOOSTERS)
@pytest.mark.parametrize("target", ["ok", "level"])
def test_categories_reach_boosted_trees_as_they_are(path: str, target: str) -> None:
    ways = {**EVERYTHING, "plan": {"encode": "native"}, "code": {"kind": "category", "encode": "native"}}
    model = fitted(path, target, prepare=ways, balance="oversample")
    assert score(model) > 0.85
    odd = NEW.head(2).with_columns(plan=pl.lit("platinum"), code=pl.lit(99))
    assert model.predict(odd).height == 2


@pytest.mark.parametrize("path", ["lightgbm.LGBMClassifier", "xgboost.XGBClassifier"])
@pytest.mark.parametrize("encode", ["native", "ordinal"])
def test_the_rules_of_a_tree_name_the_categories(path: str, encode: str) -> None:
    ways = {name: {"kind": "category", "encode": encode} for name in ("plan", "code")}
    known, params = ROWS.drop_nulls("plan"), {"n_estimators": 1, "max_depth": 3}
    model = fitted(path, rows=known, features=["plan", "code"], prepare=ways, params=params)
    rows = NEW.drop_nulls("plan")
    chances = model.outputs(rows)[:, 0]
    tree = tree_read(model, 0, depth=5)
    leaves = [place for place, node in enumerate(tree.nodes) if node.leaf]
    where = {place: rows.with_row_index("__row") for place in range(len(tree.nodes))}
    for place, node in enumerate(tree.nodes):
        if node.parent is not None:
            feature, _, said = node.rule.partition(" is ")
            wanted = said.replace(" or ", ", ").split(", ")
            assert not any("others" in value for value in wanted)
            where[place] = where[node.parent].filter(pl.col(feature).cast(pl.String).is_in(wanted))
    # The rules lead every row to one leaf, and rows of the same leaf get the same prediction.
    assert sum(where[place].height for place in leaves) == rows.height
    for place in leaves:
        assert len({round(chances[row], 6) for row in where[place]["__row"]}) <= 1


def test_rules_speak_of_dates_gaps_words_and_shares() -> None:
    def rules(target: str, features: list[str], rows: pl.DataFrame, **ways: Any) -> list[str]:
        model = fitted(TREE, target, rows, features, prepare=ways, params={"max_depth": 1})
        return [node.rule for node in tree_read(model).nodes[1:]]

    late = ROWS.with_columns(
        winter=pl.col("day").dt.month().fill_null(1) > 6, empty=pl.col("size").is_null(),
        slow=pl.col("note").str.contains("slow").fill_null(False), rare=pl.col("code") == 3,
    )  # fmt: skip
    assert rules("winter", ["day"], late, day={"parts": ["month"]}) == ["day (month) ≤ 6", "day (month) > 6"]
    assert rules("empty", ["size"], late, size={"flag": True}) == ["size is not missing", "size is missing"]
    assert rules("slow", ["note"], late, note={"kind": "text"})[0].startswith("note (slow) ≤ 0")
    assert rules("rare", ["code"], late, code={"kind": "category"}) == ["code is not 3", "code is 3"]
    assert rules("ok", ["plan"], late, plan={"encode": "target"})[0].startswith("ok by plan ≤ ")
    assert rules("ok", ["plan"], late, plan={"encode": "frequency"})[0].startswith("share of plan ≤ ")


def test_explanations_with_dates_and_texts() -> None:
    model = fitted(prepare=EVERYTHING)
    effects = {item.feature: item for item in effects_compute(model, NEW.head(40))}
    assert set(effects) == set(FEATURES)
    assert all(rank is not None for _, rank in effects["at"].points)
    dependence = {item.feature: item for item in dependence_compute(model, NEW.head(60), FEATURES)}
    # A text has no values that stand for the others.
    assert set(dependence) == {*FEATURES} - {"note"}
    assert (dependence["day"].values[0], len(dependence["day"].values)) == ("2025-01-07", 20)
    assert len(str(dependence["at"].values[0])) == len("2025-01-15T05:00")
    reasons = reasons_give(model, NEW.head(3), 6).to_list()
    base = model.outputs(model.sample).mean()  # type: ignore[arg-type]
    for given, chance in zip(reasons, model.outputs(NEW.head(3))[:, 0], strict=True):
        assert {reason["feature"] for reason in given} == set(FEATURES)
        assert base + sum(reason["effect"] for reason in given) == pytest.approx(chance, abs=0.1)
    inputs = {item.name: item for item in inputs_describe(ROWS, FEATURES)}
    assert inputs["day"].typical == str(ROWS["day"].drop_nulls().sort()[ROWS["day"].count() // 2])
    assert len(inputs["at"].typical) == len("2025-07-01T17:00")


def test_a_counterfactual_moves_a_date_as_little_as_possible() -> None:
    rows = pl.DataFrame({"day": [date(2026, 1, 1) + timedelta(days=step) for step in range(300)]})
    rows = rows.with_columns(ok=pl.col("day").dt.month() >= 7)
    model = fitted(TREE, rows=rows, features=["day"], params={"max_depth": 2})
    sample = model.matrix(rows)
    search = Search(row=sample.row(10, named=True), sample=sample, wanted=lambda some: list(model.labels(some)))
    assert search.run(1) == [{"day": datetime(2026, 7, 1)}]


@pytest.mark.parametrize("path", BOOSTERS)
@pytest.mark.parametrize("target", ["ok", "level", "amount"])
def test_early_stopping_finds_the_number_of_trees(path: str, target: str) -> None:
    path = path.replace("Classifier", "Regressor") if target == "amount" else path
    threads = {"thread_count": 1} if "catboost" in path else {"n_jobs": 1}
    ways = {**EVERYTHING, "plan": {"encode": "native"}}
    model = fitted(path, target, prepare=ways, early_stopping=10, params={**threads, "learning_rate": 0.2})
    booster = model.estimator
    while not hasattr(booster, "steps"):
        booster = booster.estimators_[0].estimator
    trees = booster[-1].tree_count_ if "catboost" in path else booster[-1].n_estimators
    assert 3 < trees < 200
    assert score(model) > 0.8


@pytest.mark.parametrize("params", [{"iterations": 7}, {"num_trees": 7, "eta": 0.3}])
def test_the_trees_of_a_booster_are_a_limit(params: dict[str, Any]) -> None:
    path = "catboost.CatBoostRegressor"
    model = fitted(path, "amount", early_stopping=5, params={**params, "thread_count": 1})
    assert model.estimator[-1].tree_count_ <= 7


def test_the_best_columns_are_kept() -> None:
    chance = np.random.default_rng(0)
    noise = pl.DataFrame({f"noise_{number}": chance.normal(size=ROWS.height) for number in range(30)})
    rows = pl.concat([ROWS, noise], how="horizontal")
    features = ["size", "plan", *noise.columns]
    best = fitted(TREE, "ok", rows, features, select=4, params={"max_depth": 3})
    assert {*names(best)} <= {"size", "plan_gold", "plan_pro", "plan_free", "plan_trial"}
    assert len(names(best)) == 4
    useful = names(fitted(TREE, "ok", rows, features, select="useful", params={"max_depth": 3}))
    assert {"size", "plan_gold", "plan_pro", "plan_free"} <= {*useful}
    # One in twenty columns without a meaning gets through.
    assert len([name for name in useful if name.startswith("noise")]) <= 3
    # The names still belong to the columns, which a constraint relies on.
    path = "lightgbm.LGBMClassifier"
    rising = fitted(path, "ok", rows, features, select=5, monotonic={"size": "increasing"})
    first = {name: pl.lit(rows[name][1]) for name in features}
    line = rows.head(50).with_columns(**{**first, "size": pl.Series(np.linspace(-3, 3, 50))})
    chances = rising.predict(line)["probability"].to_list()
    assert all(after >= before - 1e-9 for before, after in pairwise(chances))
    assert chances[-1] > chances[0]


@pytest.mark.parametrize("ensemble", ["blend", "stack"])
def test_an_ensemble_prepares_for_each_member(ensemble: str) -> None:
    pytest.importorskip("lightgbm")
    members = [
        Member(name="linear", estimator=LINEAR),
        Member(name="trees", estimator="lightgbm.LGBMClassifier", params=BOOSTERS["lightgbm.LGBMClassifier"]),
    ]
    ways = {**EVERYTHING, "plan": {"encode": "native"}}
    model = fitted(prepare=ways, members=members, ensemble=ensemble, early_stopping=5, select=20)
    assert score(model) > 0.9
    assert sum(weight for _, weight in importance_compute(model)) > 0.9


def test_a_setting_of_one_column_leaves_the_others_as_they_were() -> None:
    plain = fitted(features=["size", "plan"])
    named = fitted(features=["size", "plan"], prepare={"size": {"missing": "median"}, "plan": {"encode": "one_hot"}})
    assert names(plain) == names(named)
    np.testing.assert_allclose(plain.outputs(NEW), named.outputs(NEW))


def test_a_column_without_any_value_is_what_the_model_knows() -> None:
    model = fitted(prepare=EVERYTHING)
    empty = NEW.with_columns(day=None, plan=None, size=None, note=None)
    typed = NEW.with_columns(
        day=pl.lit(None, pl.Date), plan=pl.lit(None, pl.String), size=pl.lit(None, pl.Float64),
        note=pl.lit(None, pl.String),
    )  # fmt: skip
    assert model.predict(empty)["probability"].to_list() == model.predict(typed)["probability"].to_list()


FLOW = """\
datasets:
  people:
    connection: files
    path: people.parquet
    stored: true
  p:
    checks:
      - drift: {against: m, max_psi: 0.3}
transforms:
  fit:
    type: train_auto
    inputs: {data: people}
    outputs: {model: m}
    target: ok
    exclude: [amount, level]
    algorithms: [linear, lightgbm]
    ensemble: stack
    calibrate: sigmoid
    early_stopping: 10
    tune: {trials: 2}
    prepare:
      size: {missing: mean, flag: true, scale: robust}
      plan: {encode: native}
      note: {kind: text, words: 20}
      code: {kind: category, encode: target}
  judge:
    type: evaluate
    inputs: {model: m, data: people}
    outputs: {evaluation: e}
  score:
    type: predict
    inputs: {model: m, data: people}
    outputs: {data: p}
    reasons: 2
"""


def test_a_whole_flow_with_dates_and_texts(folder: Folder) -> None:
    pytest.importorskip("lightgbm")
    ROWS.write_parquet(folder.root / "data/people.parquet")
    folder.write("flows/main.yaml", FLOW)
    assert folder.check().diagnostics == []
    assert set(folder.build(["fit", "judge", "score"]).values()) <= {"built", "inlined"}
    local = folder.local()
    model = local.store().manifest_get("m", local.current()["m"])
    assert model
    assert model.report
    # The search leaves the number of trees to early stopping.
    tried = {name for trial in model.report.trials for name in trial.params}
    assert "learning_rate" in tried
    assert "n_estimators" not in tried
    evaluation = local.store().manifest_get("e", local.current()["e"])
    assert evaluation
    assert evaluation.report
    assert {item.feature for item in evaluation.report.losses} == set(FEATURES)
    reasons = folder.frame("p").collect()["reasons"].list.len()
    assert reasons.unique().to_list() == [2]

    def ask(type: str, **values: Any) -> dict[str, Any]:
        question = {"type": type, "node": "m", "fingerprint": local.current()["m"], **values}
        return BaseQuestion.parse(question).answer(folder.workspace())

    row = {"size": 0.5, "plan": "pro", "day": "2025-06-15", "at": "2025-07-01T09:30", "note": "fine", "code": 1}
    before = ask("score", row=row)["outputs"][0]["value"]
    answer = ask("score", row={**row, "day": "2025-12-15", "note": "late"})
    assert answer["outputs"][0]["value"] > before
    # A reason names a date as somebody would type it: a day has no time, and a time no seconds.
    said = {reason["feature"]: reason["value"] for reason in answer["reasons"]}
    assert (said["day"], said["at"]) == ("2025-12-15", "2025-07-01T09:30")
    found = ask("counterfactual", row=row, outcome="True", fixed=["size", "plan", "code", "at"], count=1)["found"]
    for change in [change for item in found for change in item["changes"]]:
        assert change["feature"] in ("day", "note")
        assert change["feature"] != "day" or date.fromisoformat(change["after"])
    with pytest.raises(DefinitionError, match="soon is no value for day, which is Date"):
        ask("score", row={**row, "day": "soon"})


def test_new_settings_make_nothing_stale() -> None:
    plain = {"type": "train", "outputs": {"model": "m"}, "target": "y", "estimator": LINEAR}
    assert not {"prepare", "select", "early_stopping"} & Train.model_validate(plain).definition().keys()
    changed = Train.model_validate({**plain, "prepare": {"x": {"missing": "constant", "fill": 0}}})
    assert changed.definition()["prepare"] == {"x": {"missing": "constant", "fill": 0}}


# The rows that give the metrics follow a rule of their own here. A model that is any good on them has seen them.
HELD = "validation: {holdout: 0.25, order: step}"


@pytest.fixture
def lab(folder: Folder) -> Folder:
    """In the first three quarters, the label is a coin. In the last one, it follows from every feature."""
    chance = random.Random(3)
    rows = []
    for step in range(1200):
        code = chance.randrange(60)
        ok = code % 2 == 0 if step >= 900 else chance.random() < 0.5
        rows.append(
            {
                "step": step, "ok": ok, "code": f"c{code}", "number": code,
                "note": f"word{code} {'even' if code % 2 == 0 else 'odd'}",
                "day": date(2020, 1, 1) + timedelta(days=code * 30 + code % 2),
                "noise": chance.random(),
            }
        )  # fmt: skip
    pl.DataFrame(rows).write_parquet(folder.root / "data/lab.parquet")
    return folder


@pytest.mark.parametrize(
    "fields",
    [
        "prepare: {code: {encode: target}, number: {kind: category, encode: target}, note: {kind: text}}",
        "prepare: {code: {encode: native}}, early_stopping: 10",
        "prepare: {code: {encode: frequency}, note: {kind: text, words: 100}}, select: 5",
        "prepare: {code: {encode: target}}, select: useful, early_stopping: 10, balance: weights",
        "prepare: {code: {encode: target}}, select: 3, early_stopping: 5, metric: roc_auc, tune: {trials: 3}",
    ],
)
def test_nothing_is_learned_from_the_rows_that_give_the_metrics(lab: Folder, fields: str) -> None:
    pytest.importorskip("lightgbm")
    manifest = train(lab, f"""\
  fit:
    {{type: train, inputs: {{data: lab}}, outputs: {{model: m}}, target: ok, estimator: lightgbm.LGBMClassifier,
     params: {{n_jobs: 1, num_leaves: 8}}, {HELD}, {fields}}}
""")  # fmt: skip
    assert manifest.metrics["roc_auc"] < 0.65
    # The version that is kept learns from these rows as well, and then it finds the rule.
    model = lab.local().tracker().model_load(manifest.model, {})  # type: ignore[arg-type]
    late = pl.read_parquet(lab.root / "data/lab.parquet").filter(pl.col("step") >= 900)
    assert metrics_measure(Answers.of(model, late))["roc_auc"] > manifest.metrics["roc_auc"] + 0.1


def test_a_row_does_not_see_its_own_label_in_the_encoding() -> None:
    """Every category has two rows. Their average label would give the answer away while the model learns."""
    chance = random.Random(5)
    rows = pl.DataFrame(
        {"key": [f"k{row // 2}" for row in range(1000)], "size": [chance.random() for _ in range(1000)]}
    )
    rows = rows.with_columns(ok=pl.col("size") + pl.Series([chance.random() for _ in range(1000)]) > 1)
    model = fitted(
        TREE, rows=rows, features=["key", "size"], prepare={"key": {"encode": "target"}}, params={"max_depth": 3}
    )
    weights = dict(importance_compute(model))
    assert weights["size"] > 0.8


def test_the_rows_that_stop_the_trees_are_no_part_of_the_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    from datenstrecke.learning import fitting

    pytest.importorskip("lightgbm")
    seen: list[int] = []

    def watch(estimator: Any, table: Any, labels: Any, weights: Any, *, patience: int) -> dict[str, Any]:
        # Categories that only the held rows have are unknown to an encoding that did not see these rows.
        seen.extend(int(value) for value in (table[:, 0] == 0))
        return original(estimator, table, labels, weights, patience=patience)

    original = fitting.watching
    monkeypatch.setattr(fitting, "watching", watch)
    rows = ROWS.with_columns(plan=pl.when(pl.int_range(pl.len()) >= 480).then(pl.lit("late")).otherwise("plan"))
    rows = rows.with_row_index("step").with_columns(pl.col("step").cast(pl.Int64))
    fitted(
        "lightgbm.LGBMClassifier", rows=rows, features=["plan"], prepare={"plan": {"encode": "frequency"}},
        early_stopping=5, validation={"holdout": 0.2, "order": "step"},
    )  # fmt: skip
    assert seen == [1] * 120


FIT = "  fit: {type: train, inputs: {data: lab}, outputs: {model: m}, target: ok, "


@pytest.mark.parametrize(
    ("fields", "place", "message"),
    [
        ("prepare: {cod: {encode: target}}", "prepare.cod", "Column cod not found. Did you mean code?"),
        ("exclude: [code], prepare: {code: {encode: target}}", "prepare.code", "code is no feature of the model"),
        ("prepare: {code: {kind: number}}", "prepare.code.kind", "code is String, which can only be read as category"),
        ("prepare: {number: {kind: text}}", "prepare.number.kind", "number is Int64, which can only be read as number"),
        ("prepare: {code: {flag: true}}", "prepare.code.flag", "code is read as category, which has no `flag`"),
        ("prepare: {code: {missing: mean}}", "prepare.code.missing", "Fill it with most_frequent, constant"),
        ("prepare: {number: {missing: constant, fill: x}}", "prepare.number.fill", "number holds numbers, and x is"),
        ("prepare: {number: {missing: constant}}", "prepare.number", "`missing: constant` and `fill` need each other"),
        ("prepare: {code: {scale: robust}}", "prepare.code.scale", "make numbers of code that can be scaled"),
        ("prepare: {day: {parts: [hour]}}", "prepare.day.parts", "day has no time of day"),
        ("prepare: {number: {words: 5}}", "prepare.number.words", "number is read as number, which has no `words`"),
        ("prepare: {code: {encode: native}}", "prepare.code.encode", "DecisionTreeClassifier takes no categories"),
        ("early_stopping: 10", "early_stopping", "DecisionTreeClassifier does not stop early like that"),
        ("monotonic: {day: increasing}", "monotonic.day", "day is read as date, and only a number rises or falls"),
        ("balance: smote, prepare: {code: {encode: native}}", "balance", "nothing lies between two categories"),
        ("select: best", "select", "useful"),
        ("prepare: {code: {encode: magic}}", "prepare.code.encode", "'one_hot'"),
    ],
)  # fmt: skip
def test_static_check(lab: Folder, fields: str, place: str, message: str) -> None:
    flow = f"{FIT}estimator: {TREE}, {fields}}}\n"
    lab.write("flows/main.yaml", "datasets:\n  lab: {connection: files, path: lab.parquet}\ntransforms:\n" + flow)
    found = lab.check().diagnostics[-1]
    assert message in found.message
    assert found.field.startswith(place)


def test_dates_and_texts_need_no_settings(lab: Folder) -> None:
    manifest = train(lab, f"{FIT}estimator: {TREE}, params: {{max_depth: 3}}, exclude: [step]}}\n")
    assert manifest.model
    assert manifest.model.schema_["day"] == "Date"


def test_a_function_gets_no_dates(lab: Folder) -> None:
    lab.write(
        "steps/fits.py",
        "import polars as pl\nfrom sklearn.base import BaseEstimator\n\n\n"
        "def fit(rows: pl.DataFrame, labels: pl.Series) -> BaseEstimator:\n    raise NotImplementedError\n",
    )
    flow = FIT.replace("train,", "train_python,") + "function: 'steps.fits:fit'}\n"
    lab.write("flows/main.yaml", "datasets:\n  lab: {connection: files, path: lab.parquet}\ntransforms:\n" + flow)
    assert "day is Date, and a function gets only numbers and texts" in lab.check().diagnostics[0].message


def test_a_warning_names_a_text_that_is_lost(lab: Folder) -> None:
    rows = pl.read_parquet(lab.root / "data/lab.parquet")
    rows.with_columns(pl.format("{} {}", "note", "step").alias("note")).write_parquet(lab.root / "data/lab.parquet")
    plain = f"{FIT}estimator: {TREE}, params: {{max_depth: 3}}, exclude: [step]}}\n"

    def warned(body: str) -> list[str]:
        report = train(lab, body).report
        assert report
        return [found.message for found in report.warnings if found.code == "free_text"]

    [message] = warned(plain)
    assert message.startswith("The model learns nothing from note: no value is in 1% of the rows")
    assert warned(plain.replace("exclude", "prepare: {note: {kind: text}}, exclude")) == []


def test_drift_leaves_free_text_out() -> None:
    before = pl.LazyFrame({"note": [f"order {row}" for row in range(200)], "plan": ["a", "b"] * 100})
    after = pl.LazyFrame({"note": [f"order {row}" for row in range(200, 400)], "plan": ["a", "b"] * 100})

    def judge(**values: Any) -> str:
        check = BaseCheck.parse({"drift": {"against": "m", **values}})
        return check.verdict({}, Subject(after, Context(run_date=DAY), references={"m": before})).status

    assert judge() == "passed"
    assert judge(columns=["note"]) == "failed"


@pytest.mark.parametrize(
    ("column", "feature"),
    [
        ("spend", "spend"),
        ("plan_pro", "plan"),
        ("plan_type_b", "plan_type"),
        ("signup (month)", "signup"),
        ("note (refund)", "note"),
        ("spend (missing)", "spend"),
        ("planning", ""),
    ],
)
def test_a_prepared_column_belongs_to_its_feature(column: str, feature: str) -> None:
    assert feature_of(column, ["plan", "plan_type", "spend", "signup", "note"]) == feature
