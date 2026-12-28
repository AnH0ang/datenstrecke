"""What an evaluation records besides its metrics, and the options of evaluate and predict."""

from collections.abc import Callable
from functools import cache

import numpy
import polars as pl
import pytest
from sklearn.dummy import DummyClassifier

from datenstrecke.engine.checks import BaseCheck, Subject
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.counterfactuals import Search
from datenstrecke.engine.learning.effects import dependence_compute, effects_compute
from datenstrecke.engine.learning.fairness import Fairness, fairness_compare, ratio
from datenstrecke.engine.learning.features import matrix
from datenstrecke.engine.learning.fitting import recipe_fit
from datenstrecke.engine.learning.groups import groups_count, groups_name
from datenstrecke.engine.learning.importance import importance_permuted
from datenstrecke.engine.learning.judge import Judge
from datenstrecke.engine.learning.metrics import metrics_measure
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.profit import Profit
from datenstrecke.engine.learning.reasons import reasons_give
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.learning.report import Questions, Report, model_report
from datenstrecke.engine.learning.shapley import contributions
from datenstrecke.engine.learning.thresholds import thresholds_count
from datenstrecke.engine.learning.trees import tree_read, trees_count
from datenstrecke.engine.learning.warnings import Subject as Examined
from datenstrecke.engine.learning.warnings import warnings_find
from datenstrecke.engine.tests.conftest import DAY, Folder
from datenstrecke.engine.transforms.predict import Predict
from datenstrecke.engine.transforms.train import Train
from datenstrecke.engine.verify import aggregate

ROWS = pl.DataFrame(
    {
        "spend": [float(i * 37 % 100) for i in range(400)],
        "age": [20 + i * 13 % 60 for i in range(400)],
        "plan": [("free", "basic", "pro")[i % 3] for i in range(400)],
        "noise": [float(i * 71 % 97) for i in range(400)],
    }
).with_columns(
    leaves=(pl.col("spend") < 40) | (pl.col("plan") == "free") & (pl.col("spend") < 70),
    level=pl.when(pl.col("spend") < 30).then(pl.lit("low")).when(pl.col("spend") < 70).then(pl.lit("mid"))
    .otherwise(pl.lit("top")),
    value=3 * pl.col("spend") + pl.col("age"),
)  # fmt: skip
FEATURES = ["spend", "age", "plan", "noise"]


TREE = "sklearn.tree.DecisionTreeClassifier"
LOGISTIC = "sklearn.linear_model.LogisticRegression"
FOREST = "sklearn.ensemble.RandomForestClassifier"
LINEAR = "sklearn.linear_model.LinearRegression"


def fitted(
    estimator: str, target: str, features: list[str] = FEATURES, rows: pl.DataFrame = ROWS, **params: object
) -> Model:
    return combined([Member(name="one", estimator=estimator, params=params)], target, features, rows)


def combined(
    members: list[Member], target: str, features: list[str] = FEATURES, rows: pl.DataFrame = ROWS, **more: object
) -> Model:
    recipe = Recipe.model_validate({"target": target, "features": features, "members": members, **more})
    estimator = recipe_fit(recipe, rows, "regression" if target == "value" else "classification")
    schema = {name: str(rows.schema[name]) for name in features}
    return Model(estimator, features, target, schema=schema, sample=rows)


# Trained when a test asks for them, because every pytest worker imports this file.
@cache
def leaves() -> Model:
    return fitted(TREE, "leaves", max_depth=4, random_state=0)


@cache
def level() -> Model:
    return fitted(TREE, "level", max_depth=4, random_state=0)


@cache
def value() -> Model:
    return fitted(LINEAR, "value")


def said(truth: list[bool], predicted: list[bool]) -> Answers:
    """Some predictions, whatever made them."""
    model = Model(DummyClassifier().fit([[0], [0]], [False, True]), [], "truth")
    return Answers(model, pl.DataFrame({"truth": truth, "prediction": predicted}))


@pytest.mark.parametrize("made", [leaves, level, value], ids=["two classes", "three classes", "a number"])
def test_contributions_add_up_to_the_prediction(made: Callable[[], Model]) -> None:
    model = made()
    rows = matrix(ROWS.head(30), FEATURES)
    base, shares = contributions(model.outputs, rows, matrix(ROWS, FEATURES))
    numpy.testing.assert_allclose(base + shares.sum(axis=1), model.outputs(rows), atol=1e-9)
    assert abs(shares[:, FEATURES.index("noise")]).max() < 0.05 * abs(shares).max()


def test_contributions_of_a_linear_model_are_its_terms() -> None:
    rows, everyone = matrix(ROWS.head(20), FEATURES), matrix(ROWS, FEATURES)
    _, shares = contributions(value().outputs, rows, everyone, orders=200)
    expected = 3 * (rows["spend"] - everyone["spend"].mean()).to_numpy()
    numpy.testing.assert_allclose(shares[:, 0, 0], expected, atol=6)


def test_reasons_name_what_moved_a_row() -> None:
    row = pl.DataFrame({"spend": [5.0], "age": [30], "plan": ["pro"], "noise": [1.0]})
    (first, second), *_ = reasons_give(leaves(), row, 2).to_list()
    assert (first["feature"], first["value"]) == ("spend", "5.0")
    assert first["effect"] > 0.3
    assert abs(second["effect"]) <= abs(first["effect"])
    assert reasons_give(leaves(), row.clear(), 2).len() == 0


def test_the_loss_and_the_effect_find_the_features_that_matter() -> None:
    losses = importance_permuted(leaves(), ROWS, Judge("roc_auc"))
    assert [item.feature for item in losses[:2]] == ["spend", "plan"]
    assert losses[-1].loss == pytest.approx(0, abs=1e-3)
    # Of an error, more is worse, and the feature that matters still comes first.
    assert importance_permuted(value(), ROWS, Judge("rmse"))[0].feature == "spend"
    # A function of the project says itself whether less of it is better.
    own = Judge("missed", {"missed": lambda rows: (rows["leaves"] & ~rows["prediction"]).mean()}, frozenset({"missed"}))
    assert [item.feature for item in importance_permuted(leaves(), ROWS, own)[:2]] == ["spend", "plan"]
    effects = effects_compute(leaves(), ROWS.head(50))
    assert effects[0].feature == "spend"
    assert len(effects[0].points) == 50
    assert [rank for _, rank in next(item for item in effects if item.feature == "plan").points[:1]] == [None]


def test_dependence_follows_the_feature() -> None:
    spend, plan = dependence_compute(value(), ROWS, ["spend", "plan"])
    rises = numpy.diff(spend.average[""]) / numpy.diff(spend.values)
    numpy.testing.assert_allclose(rises, 3, atol=0.01)
    assert (plan.values, len(spend.lines[0])) == (["basic", "free", "pro"], len(spend.values))
    several = dependence_compute(level(), ROWS, ["spend"])[0]
    assert (list(several.average), several.lines) == (["low", "mid", "top"], [])


def test_the_counts_at_a_threshold_give_its_metrics() -> None:
    noisy = fitted(LOGISTIC, "leaves", C=0.0001)
    counts = {row[0]: row[1:] for row in thresholds_count(Answers.of(noisy, ROWS), 0.415)}
    assert len(counts) == 100
    for at in (0.3, 0.415, 0.6):
        tp, fp, fn, tn = counts[at]
        assert tp + fp + fn + tn == 400
        assert (tp + tn) / 400 == metrics_measure(Answers.of(noisy, ROWS, at))["accuracy"]


def test_profit_is_an_average_per_row() -> None:
    answers = said([True, True, False, False], [True, False, True, False])
    profit = Profit(true_positive=100, false_positive=-10, false_negative=-50, true_negative=2)
    assert profit.average(answers) == pytest.approx((100 - 10 - 50 + 2) / 4)
    with pytest.raises(ValueError, match="at least one value"):
        Profit()


def test_groups_cut_numbers_and_count_small_ones_together() -> None:
    quarters = groups_name(pl.Series("x", [*range(100), None])).value_counts(sort=True)
    assert set(quarters["x"]) == {"up to 25", "25 to 50", "50 to 74", "over 74", "(empty)"}
    many = groups_name(pl.Series("x", [f"g{i % 30}" for i in range(300)] + ["g1"] * 5))
    assert (many.n_unique(), "(others)" in many) == (21, True)
    days = pl.Series("x", [2, 10, 2, 10, 10, 1])
    assert groups_count(days, groups_name(days)) == [("1", 1), ("2", 2), ("10", 3)]
    texts = pl.Series("x", ["b", "a", "a", None])
    assert groups_count(texts, groups_name(texts)) == [("a", 2), ("(empty)", 1), ("b", 1)]


def test_fairness_divides_the_lowest_rate_by_the_highest() -> None:
    predicted = [True, True, False, False] * 10 + [True, False, False, False] * 10
    answers = said([True, True, False, False] * 20, predicted)
    frame = pl.DataFrame({"sex": ["m"] * 40 + ["f"] * 40})
    (found,) = fairness_compare(answers, frame, Fairness(columns=["sex"]))
    assert {group.value: (group.selected, group.found, group.right) for group in found.groups} == {
        "m": (0.5, 1, 1), "f": (0.25, 0.5, 1),
    }  # fmt: skip
    assert found.measures == {
        "demographic_parity": 0.5, "equal_opportunity": 0.5, "equalized_odds": 0.5, "predictive_parity": 1,
    }  # fmt: skip


def test_tiny_rates_are_alike() -> None:
    assert (ratio([0.0, 0.01]), ratio([0.0, 0.5]), ratio([0.4, None, 0.5]), ratio([0.4])) == (1, 0, 0.8, None)


def reported(model: Model) -> Report:
    answers = Answers.of(model, ROWS)
    return model_report(answers, ROWS, Judge(""), metrics_measure(answers), Questions(explain=False))


def test_every_class_of_several_has_its_curves() -> None:
    report = reported(level())
    assert (report.curves, list(report.class_curves)) == ({}, ["low", "mid", "top"])
    assert [score.label for score in report.classes] == ["low", "mid", "top"]
    assert set(report.class_curves["low"]) == {"roc", "precision_recall", "calibration", "gain", "lift", "density"}
    # The cumulative gain ends when every row is taken, and the lift ends at chance.
    assert (report.class_curves["low"]["gain"][-1], report.class_curves["low"]["lift"][-1]) == ([1, 1], [1, 1])
    assert (report.thresholds, report.losses) == ([], [])


def test_mistakes_are_found_where_the_model_is_blind() -> None:
    report = reported(fitted(TREE, "leaves", ["spend", "plan"], max_depth=1))
    assert report.mistakes
    worst = max(report.mistakes.nodes, key=lambda node: node.value or 0)
    path, place = [], report.mistakes.nodes.index(worst)
    while (parent := report.mistakes.nodes[place].parent) is not None:
        path.append(report.mistakes.nodes[place].rule)
        place = parent
    assert "plan is free" in path
    assert (worst.value or 0) > 0.9


@pytest.mark.parametrize(
    ("estimator", "params", "target", "total", "unit"),
    [
        ("tree.DecisionTreeRegressor", {"max_depth": 2}, "value", 1, "value"),
        ("ensemble.ExtraTreesClassifier", {"n_estimators": 3, "max_depth": 2}, "level", 3, "share"),
        ("ensemble.RandomForestRegressor", {"n_estimators": 4, "max_depth": 2}, "value", 4, "value"),
        ("ensemble.GradientBoostingRegressor", {"n_estimators": 5, "max_depth": 2}, "value", 5, "score"),
        ("ensemble.HistGradientBoostingClassifier", {"max_iter": 3, "max_leaf_nodes": 4}, "level", 9, "score"),
    ],
)
def test_the_trees_of_scikit_learn(estimator: str, params: dict, target: str, total: int, unit: str) -> None:
    model = fitted(f"sklearn.{estimator}", target, **params)
    tree = tree_read(model, total - 1)
    assert (trees_count(model), tree.total, tree.unit) == (total, total, unit)
    root, first, *_ = tree.nodes
    assert (root.parent, root.rule, first.parent) == (None, "", 0)
    below = [node.rows or 0 for node in tree.nodes if node.parent == 0]
    assert sum(below) == root.rows


def test_the_trees_of_lightgbm() -> None:
    pytest.importorskip("lightgbm")
    model = fitted("lightgbm.LGBMClassifier", "level", n_estimators=4, num_leaves=5, verbosity=-1)
    tree = tree_read(model, 5, depth=2)
    assert (tree.total, tree.nodes[0].rows) == (12, 400)
    assert max(sum(1 for _ in ancestors(tree.nodes, place)) for place in range(len(tree.nodes))) == 2
    assert any(not node.leaf for node in tree.nodes[1:])


def test_the_trees_of_xgboost() -> None:
    pytest.importorskip("xgboost")
    # A blend of one gives its classes their names back, and the trees are inside of it.
    model = fitted("xgboost.XGBClassifier", "leaves", n_estimators=4, max_depth=2)
    tree = tree_read(model, 3)
    assert (tree.total, tree.number, tree.unit) == (4, 3, "score")
    root, first, *_ = tree.nodes
    assert (root.rows, root.rule, first.rule) == (None, "", tree.nodes[1].rule)
    assert all(node.value is not None for node in tree.nodes if node.leaf)
    assert {node.rule.split(" ")[0] for node in tree.nodes[1:]} <= set(FEATURES)


def test_the_trees_of_an_ensemble_are_counted_from_one_member_to_the_next() -> None:
    members = [
        Member(name="linear", estimator=LOGISTIC),
        Member(name="small", estimator=TREE, params={"max_depth": 1}),
        Member(name="forest", estimator=FOREST, params={"n_estimators": 3, "max_depth": 2}),
    ]
    for ensemble in ("blend", "stack"):
        model = combined(members, "leaves", ensemble=ensemble)
        assert trees_count(model) == 4
        assert (len(tree_read(model, 0).nodes), tree_read(model, 0).number) == (3, 0)
        assert (len(tree_read(model, 3).nodes) > 3, tree_read(model, 3).number) == (True, 3)
        with pytest.raises(StepError, match="no tree 5"):
            tree_read(model, 4)


def ancestors(nodes: list, place: int):  # type: ignore[no-untyped-def]
    while (parent := nodes[place].parent) is not None:
        yield parent
        place = parent


def test_rules_speak_of_the_columns_of_the_table() -> None:
    rows = ROWS.with_columns(vip=pl.col("age") > 70)
    model = fitted(TREE, "vip", ["plan"], rows)
    assert {node.rule for node in tree_read(model).nodes[1:3]} <= {
        f"plan is {no}{name}" for name in ("free", "basic", "pro") for no in ("", "not ")
    }
    twin = fitted(TREE, "leaves", ["vip"], rows)
    assert [node.rule for node in tree_read(twin).nodes[1:]] == ["vip is false", "vip is true"]
    assert trees_count(fitted(LOGISTIC, "leaves")) == 0


def test_a_counterfactual_changes_as_little_as_possible() -> None:
    rows = matrix(ROWS, FEATURES)
    row = {"spend": 10.0, "age": 30.0, "plan": "pro", "noise": 5.0}

    def stays(frame: pl.DataFrame) -> list[bool]:
        return [not value for value in leaves().labels(frame)]

    search = Search(row=row, sample=rows, wanted=stays)
    best = search.run(3)[0]
    assert search.changed(best) == ["spend"]
    # The nearest spend at which a customer on this plan stays.
    assert best["spend"] == pytest.approx(40, abs=1)
    assert Search(row=row, sample=rows, wanted=stays, fixed=frozenset({"spend"})).run(3) == []


def examined(model: Model, rows: pl.DataFrame, metric: str, **values: object) -> dict[str, str]:
    answers = Answers.of(model, rows)
    subject = Examined(answers, rows, metric, metrics_measure(answers), **values)  # type: ignore[arg-type]
    return {found.code: found.message for found in warnings_find(subject)}


def test_warnings_after_training() -> None:
    found = examined(leaves(), ROWS.head(50), "roc_auc", learned=ROWS, before={"roc_auc": 1.0})
    assert set(found) == {"few_rows", "leakage"}
    assert "Only 50 rows" in found["few_rows"]
    keyed = ROWS.with_row_index("id").with_columns(id=pl.col("id").cast(pl.Int64), one=pl.lit(1.0))
    guess = fitted(LOGISTIC, "leaves", ["id", "one", "noise"], keyed)
    found = examined(guess, keyed, "f1", learned=keyed, before={"f1": 0.9})
    assert {"overfitting", "unused_features", "no_skill"} <= set(found)
    assert (
        found["unused_features"]
        == "one has one value only; id looks like a row number or a key. Leave such columns out"
    )


def test_warnings_after_an_evaluation() -> None:
    assert "seen_rows" in examined(leaves(), ROWS, "roc_auc")
    others = ROWS.with_columns(pl.col("noise") + 0.5)
    assert "seen_rows" not in examined(leaves(), others, "roc_auc")
    assert "shifted" in examined(value(), others.with_columns(pl.col("value").shuffle(1)), "r2", before={"r2": 0.9})
    rare = ROWS.with_columns(leaves=pl.int_range(pl.len()) < 10)
    assert "Only 2.5% of the rows are True" in examined(leaves(), rare, "roc_auc")["imbalance"]


def test_an_expectation_on_a_segment() -> None:
    frame = pl.LazyFrame({"plan": ["free"] * 10 + ["pro"] * 10, "prediction": [True] * 8 + [False] * 11 + [None]})
    context = Context(run_date=DAY)

    def judge(**values: object) -> tuple[str, str]:
        check = BaseCheck.parse({"share": {"expr": "prediction", **values}})
        verdict = check.verdict(aggregate(frame, {"check": check}, context)["check"], Subject(frame, context))
        return verdict.status, verdict.detail

    assert judge(where="plan = 'free'", min=0.8) == ("passed", "80.0% of 10 rows")
    assert judge(where="plan = 'free'", min=0.9) == ("failed", "80.0% of 10 rows, expected at least 90.0%")
    assert judge(max=0.3) == ("failed", "40.0% of 20 rows, expected at most 30.0%")
    assert judge(where="plan = 'gold'", min=0.9) == ("failed", "No row is in the segment")
    check = BaseCheck.parse({"share": {"where": "plan = 'free'", "expr": "prediction", "min": 0.9}})
    broken = check.violations(frame, context)
    assert broken is not None
    assert broken.collect().height == 2


def test_new_options_make_nothing_stale() -> None:
    wiring = {"type": "predict", "inputs": {"model": "m", "data": "d"}, "outputs": {"data": "p"}}
    assert Predict.model_validate(wiring).definition() == wiring
    assert Predict.model_validate({**wiring, "reasons": 3}).definition()["reasons"] == 3
    train = {"type": "train", "outputs": {"model": "m"}, "target": "y", "estimator": "sklearn.linear_model.Ridge"}
    assert "learning_curve" not in Train.model_validate(train).definition()
    assert Train.model_validate({**train, "learning_curve": True}).definition()["learning_curve"]


FLOW = """\
datasets:
  people: {connection: files, path: people.parquet}
transforms:
  fit:
    type: train
    inputs: {data: people}
    outputs: {model: m}
    target: leaves
    features: [spend, age, plan, noise]
    estimator: sklearn.linear_model.LogisticRegression
    learning_curve: true
  judge:
    type: evaluate
    inputs: {model: m, data: people}
    outputs: {evaluation: e}
    threshold: 0.7
    profit: {true_positive: 5, false_positive: -1}
    groups: [level]
    fairness: {columns: [plan]}
  score:
    type: predict
    inputs: {model: m, data: people}
    outputs: {data: p}
    threshold: 0.7
    reasons: 2
    overrides:
      - {when: age > 70 AND probability < 0.9, prediction: true, name: old}
      - {when: plan = 'pro', prediction: false}
"""


@pytest.fixture
def people(shop: Folder) -> Folder:
    ROWS.write_parquet(shop.root / "data/people.parquet")
    shop.write("flows/main.yaml", FLOW)
    return shop


def test_a_flow_with_every_option(people: Folder) -> None:
    assert people.check().diagnostics == []
    assert set(people.build(["fit", "judge", "score"]).values()) == {"built", "inlined"}
    store, current = people.local().store(), people.local().current()
    model, evaluation = store.manifest_get("m", current["m"]), store.manifest_get("e", current["e"])
    assert model
    assert model.report
    assert model.model
    assert [stage.rows for stage in model.report.learning] == [32, 80, 160, 240, 320]
    assert [(item.name, item.typical) for item in model.model.inputs][2] == ("plan", "free")
    assert store.sample_get(model).height == 400  # type: ignore[union-attr]
    assert evaluation
    assert evaluation.report
    assert {"profit", "parity_plan"} <= evaluation.metrics.keys()
    assert (evaluation.report.threshold, len(evaluation.report.dependence)) == (0.7, 4)
    rows = people.frame("p").collect()
    assert rows.columns[-4:] == ["prediction", "probability", "reasons", "override"]
    old = (pl.col("age") > 70) & (pl.col("probability") < 0.9)
    said = pl.when(old).then(True).when(pl.col("plan") == "pro").then(False).otherwise(pl.col("probability") >= 0.7)
    assert rows.select((pl.col("prediction") == said).all()).item()
    assert set(rows["override"]) == {"old", "plan = 'pro'", None}
    assert {len(reasons) for reasons in rows["reasons"]} == {2}


@pytest.mark.parametrize(
    ("old", "new", "field", "message"),
    [
        ("groups: [level]", "groups: [levl]", "groups", "Column levl not found. Did you mean level?"),
        ("fairness: {columns: [plan]}", "fairness: {columns: [pln]}", "fairness.columns", "Did you mean plan?"),
        ("when: age > 70", "when: agee > 70", "overrides.0.when", "Did you mean age?"),
        ("target: leaves", "target: level", "", "needs a model with two classes"),
    ],
)
def test_static_check_of_the_options(people: Folder, old: str, new: str, field: str, message: str) -> None:
    people.replace("flows/main.yaml", old, new)
    if field:
        (found,) = people.check().diagnostics
        assert (found.field, message in found.message) == (field, True)
    else:
        # What the classes are is known once the model has been trained.
        people.build(["fit"])
        assert {item.field for item in people.check().diagnostics if message in item.message} == {"threshold"}


def test_an_override_says_a_class_of_the_model(people: Folder) -> None:
    people.build(["fit"])
    people.replace("flows/main.yaml", "prediction: true, name: old", "prediction: gone, name: old")
    (found,) = people.check().diagnostics
    assert (found.field, found.message) == (
        "overrides.0.prediction", "The model never predicts gone. Its classes: False, True",
    )  # fmt: skip


def test_a_threshold_can_be_a_parameter(people: Folder) -> None:
    people.write("datenstrecke.yaml", "version: 2\nproject: shop\nparams: {at: {type: float, default: 1.5}}\n")
    people.replace("flows/main.yaml", "threshold: 0.7\n    reasons", "threshold: ${params.at}\n    reasons")
    (found,) = people.check().diagnostics
    assert (found.field, found.message) == ("threshold", "${params.at} is 1.5. A threshold is between 0 and 1")
