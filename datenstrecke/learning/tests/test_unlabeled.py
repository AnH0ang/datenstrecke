"""Models without a target: groups of similar rows, and rows that are unlike the others."""

from datetime import date, timedelta
from typing import Any

import numpy as np
import polars as pl
import pytest

from datenstrecke.core.exceptions import StepError
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.registry.questions import BaseQuestion
from datenstrecke.runs.executor import plan_run
from datenstrecke.snapshots.manifest import Manifest

GUESTS = "datasets:\n  guests: {connection: files, path: guests.parquet}\ntransforms:\n"
FIELDS = "exclude: [guest]"
SCORE = "  score: {type: predict, inputs: {model: m, data: guests}, outputs: {data: p}}\n"
GROUPS = {"business": 120, "family": 60, "student": 30}


def clusters(fields: str = FIELDS) -> str:
    return f"  find: {{type: train_clusters, inputs: {{data: guests}}, outputs: {{model: m}}, {fields}}}\n"


def anomalies(fields: str = FIELDS) -> str:
    return f"  find: {{type: train_anomalies, inputs: {{data: guests}}, outputs: {{model: m}}, {fields}}}\n"


@pytest.fixture
def hotel(lab: Folder) -> Folder:
    """Guests of three kinds that differ in every column, in a mixed order."""
    random = np.random.default_rng(1)
    parts = []
    for (group, rows), nights, price, board, month in zip(
        GROUPS.items(), (1.5, 7, 3), (180, 120, 40), ("none", "full", "none"), (2, 7, 9), strict=True
    ):
        parts.append(
            pl.DataFrame(
                {
                    "group": [group] * rows,
                    "nights": random.normal(nights, 0.4, rows),
                    "price": random.normal(price, 8, rows).round(0).astype(int),
                    "board": [board] * rows,
                    "loyal": [group == "business"] * rows,
                    "arrives": [
                        date(2026, month, 1) + timedelta(days=int(day)) for day in random.integers(0, 20, rows)
                    ],
                }
            )
        )
    guests = pl.concat(parts).sample(fraction=1, shuffle=True, seed=0).with_row_index("guest")
    guests.write_parquet(lab.root / "data/guests.parquet")
    return lab


@pytest.fixture
def held(hotel: Folder) -> pl.DataFrame:
    """Which kind each guest really is."""
    return pl.read_parquet(hotel.root / "data/guests.parquet").select("guest", "group")


def learn(folder: Folder, transform: str) -> Manifest:
    """Train without the column that says the group."""
    path = folder.root / "data/guests.parquet"
    pl.read_parquet(path).drop("group", strict=False).write_parquet(path)
    folder.write("flows/main.yaml", GUESTS + transform)
    return trained(folder)


def trained(folder: Folder) -> Manifest:
    assert folder.check().diagnostics == []
    folder.build(["m"])
    manifest = folder.local().store().manifest_get("m", folder.local().current()["m"])
    assert manifest
    return manifest


@pytest.mark.parametrize("algorithm", ["kmeans", "gaussian_mixture", "bayesian_mixture"])
def test_groups_are_found_with_their_number(hotel: Folder, held: pl.DataFrame, algorithm: str) -> None:
    # The weekdays of a date are seven groups of their own, which a mixture would find as well.
    fields = f"exclude: [guest, arrives], algorithm: {algorithm}, clusters: [2, 6]"
    manifest = learn(hotel, clusters(fields) + SCORE)
    assert manifest.report
    assert manifest.report.clusters
    assert manifest.model
    assert (manifest.metrics["clusters"], manifest.model.task, manifest.model.target) == (3, "clustering", "")
    assert manifest.metrics["silhouette"] > 0.5
    # The largest one is the first.
    assert [item.rows for item in manifest.report.clusters.clusters] == list(GROUPS.values())
    numbers = [trial.params for trial in manifest.report.trials]
    searched = [{name: number} for number in range(2, 7) for name in numbers[0]] if numbers else []
    assert numbers == searched
    assert bool(numbers) is (algorithm != "bayesian_mixture")
    assert hotel.build(["p"])["score"] in ("built", "inlined")
    scored = hotel.frame("p").collect().join(held, on="guest")
    assert scored.group_by("group").agg(pl.col("prediction").unique()).sort("group").to_dicts() == [
        {"group": "business", "prediction": ["Cluster 1"]},
        {"group": "family", "prediction": ["Cluster 2"]},
        {"group": "student", "prediction": ["Cluster 3"]},
    ]
    assert ("probability" in scored.columns) is (algorithm != "kmeans")


def test_a_cluster_has_what_sets_it_apart(hotel: Folder) -> None:
    report = learn(hotel, clusters(f"{FIELDS}, clusters: 3")).report
    assert report
    assert report.clusters
    traits = {(item.feature, item.value): item for item in report.clusters.traits}
    # Of two values, one says it all.
    assert {("nights", ""), ("price", ""), ("board", "none"), ("loyal", "true"), ("arrives", "")} == set(traits)
    price = traits["price", ""]
    assert price.inside == pytest.approx([180, 120, 40], abs=5)
    # The others of the students are the business people and the families, by their number.
    assert price.outside[2] == pytest.approx((180 * 120 + 120 * 60) / 180, abs=5)
    assert price.apart[0] > 0 > price.apart[2]
    assert (traits["board", "none"].kind, traits["board", "none"].inside) == ("share", [1, 0, 1])
    days = traits["arrives", ""]
    assert (days.kind, date(1970, 1, 1) + timedelta(days=days.inside[1] or 0) > date(2026, 7, 1)) == ("date", True)
    strongest = [max(map(abs, item.apart)) for item in report.clusters.traits]
    assert strongest == sorted(strongest, reverse=True)
    assert len(report.clusters.picture.points) == sum(GROUPS.values())
    assert 0.5 < report.clusters.picture.kept <= 1


def test_clusters_get_names(hotel: Folder) -> None:
    named = clusters(f"{FIELDS}, clusters: 3, names: {{1: Business, 3: Students, 5: Nobody}}")
    manifest = learn(
        hotel, named + SCORE.replace("}}", "}, reasons: 2, overrides: [{when: price > 170, prediction: Business}]}")
    )
    assert manifest.model
    assert manifest.report
    assert manifest.model.classes == ["Business", "Cluster 2", "Students"]
    assert [found.code for found in manifest.report.warnings] == ["names"]
    hotel.build(["p"])
    scored = hotel.frame("p").collect()
    assert set(scored["prediction"]) == {"Business", "Cluster 2", "Students"}
    # The largest reasons speak for the cluster that the row is in.
    assert scored.select(pl.col("reasons").list.first().struct.field("effect") > 0).to_series().all()
    hotel.replace("flows/main.yaml", "prediction: Business", "prediction: Pirates")
    [found] = hotel.check().diagnostics
    assert found.message == "The model never predicts Pirates. Its classes: Business, Cluster 2, Students"


def test_a_cluster_is_asked_like_a_class(hotel: Folder) -> None:
    learn(hotel, clusters(f"{FIELDS}, clusters: 3, names: {{3: Students}}"))

    def ask(type: str, **values: Any) -> dict[str, Any]:
        row = {"nights": 7, "price": 118, "board": "full", "loyal": False, "arrives": "2026-07-10"}
        question = {"type": type, "node": "m", "fingerprint": hotel.local().current()["m"], "row": row, **values}
        return BaseQuestion.parse(question).answer(hotel.workspace())

    answer = ask("score")
    assert answer["prediction"] == "Cluster 2"
    assert [item["outcome"] for item in answer["outputs"]] == ["Cluster 1", "Cluster 2", "Students"]
    found = ask("counterfactual", outcome="Students")["found"]
    assert found
    assert found[0]["value"] == 1


def test_strange_rows_are_marked(hotel: Folder) -> None:
    path = hotel.root / "data/guests.parquet"
    odd = {"nights": 60.0, "price": 900, "board": "half"}
    guests = pl.read_parquet(path)
    first = pl.col("guest") == 0
    changed = guests.with_columns(
        pl.when(first).then(pl.lit(value)).otherwise(name).alias(name) for name, value in odd.items()
    )
    changed.write_parquet(path)
    manifest = learn(hotel, anomalies(f"{FIELDS}, share: 0.02") + SCORE.replace("}}", "}, reasons: 2}"))
    assert manifest.model
    assert manifest.report
    found = manifest.report.anomalies
    assert found
    assert (manifest.model.task, manifest.model.classes) == ("anomalies", [False, True])
    assert manifest.metrics == {"anomalies": 5, "share": pytest.approx(5 / 210)}
    assert (found.rows, sum(found.counts), len(found.edges)) == (5, 210, len(found.counts) + 1)
    hotel.build(["p"])
    scored = hotel.frame("p").collect()
    assert scored["prediction"].sum() == 5
    assert (scored["prediction"] == (scored["score"] > found.limit)).mean() > 0.99
    strangest = scored.sort("score", descending=True).row(0, named=True)
    assert strangest["guest"] == 0
    assert {reason["feature"] for reason in strangest["reasons"]} <= set(odd)
    assert all(reason["effect"] > 0 for reason in strangest["reasons"])


def test_the_strangest_rows_come_with_reasons(hotel: Folder) -> None:
    path = hotel.root / "data/guests.parquet"
    guests = pl.read_parquet(path)
    guests.with_columns(price=pl.when(pl.col("guest") == 7).then(900).otherwise("price")).write_parquet(path)
    learn(hotel, anomalies("features: [nights, price], share: 0.02"))
    question = {"type": "strangest", "node": "m", "fingerprint": hotel.local().current()["m"], "limit": 8}
    answer = BaseQuestion.parse(question).answer(hotel.workspace())
    assert (answer["total"], answer["marked"], len(answer["rows"])) == (210, 5, 8)
    scores = [row["score"] for row in answer["rows"]]
    assert scores == sorted(scores, reverse=True)
    assert [row["marked"] for row in answer["rows"]] == [True] * 5 + [False] * 3
    first = answer["rows"][0]
    assert (first["values"]["guest"], first["reasons"][0]["feature"], first["reasons"][0]["value"]) == (
        7,
        "price",
        "900",
    )
    # Other rows are not those that the version learned from.
    guests.head(100).write_parquet(path)
    with pytest.raises(StepError, match="are gone"):
        BaseQuestion.parse(question).answer(hotel.workspace())


@pytest.mark.parametrize(
    ("transform", "field", "message"),
    [
        (clusters("exclude: [name]"), "exclude", "Column name not found"),
        (clusters(f"{FIELDS}, prepare: {{board: {{encode: target}}}}"), "prepare.board.encode", "needs a model with a"),
        (clusters(f"{FIELDS}, prepare: {{board: {{encode: native}}}}"), "prepare.board.encode", "or use frequency"),
        (clusters(f"{FIELDS}, prepare: {{price: {{words: 3}}}}"), "prepare.price.words", "price is read as number"),
        (clusters(f"{FIELDS}, params: {{n_clusters: 3}}"), "params.n_clusters", "set by the field `clusters`"),
        (
            clusters(f"{FIELDS}, params: {{max_itre: 3}}"),
            "params.max_itre",
            "KMeans has no parameter max_itre. Did you",
        ),
        (anomalies(f"{FIELDS}, params: {{contamination: 0.1}}"), "params.contamination", "set by the field `share`"),
    ],
)
def test_what_cannot_be_fitted_is_told_before(hotel: Folder, transform: str, field: str, message: str) -> None:
    hotel.write("flows/main.yaml", GUESTS + transform)
    [found] = hotel.check().diagnostics
    assert found.field == field
    assert message in found.message


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ("clusters: 1", "greater than or equal to 2"),
        ("clusters: [5, 3]", "Give the smallest number of clusters first"),
        ("names: {1: Cluster 2}", "Two clusters are called Cluster 2"),
        ("features: [price]", "Give features or exclude, not both"),
    ],
)
def test_wrong_settings_are_named(hotel: Folder, fields: str, message: str) -> None:
    hotel.write("flows/main.yaml", GUESTS + clusters(f"{FIELDS}, {fields}"))
    assert any(message in found.message for found in hotel.check().diagnostics)


@pytest.mark.parametrize("transform", [clusters(), anomalies()])
def test_what_needs_a_target_refuses(hotel: Folder, transform: str) -> None:
    evaluate = "  measure: {type: evaluate, inputs: {model: m, data: guests}, outputs: {evaluation: e}}\n"
    hotel.write("flows/main.yaml", GUESTS + transform + evaluate)
    [found] = hotel.check().diagnostics
    assert (found.node, found.field) == ("measure", "inputs.model")
    assert "there is no truth to measure it by" in found.message
    hotel.write("flows/main.yaml", GUESTS + transform + SCORE.replace("}}", "}, threshold: 0.4}"))
    [found] = hotel.check().diagnostics
    assert found.message == "A threshold needs a model with two classes that gives probabilities"


@pytest.mark.parametrize(
    "fields", ["type: train, estimator: sklearn.linear_model.LogisticRegression", "type: train_auto"]
)
def test_a_target_that_is_not_chosen_yet_is_still_missing(hotel: Folder, fields: str) -> None:
    """The Studio starts a training like this. It must not count as one that learns without a target."""
    new = f'  fit: {{{fields}, inputs: {{data: guests}}, outputs: {{model: m}}, target: ""}}\n'
    hotel.write("flows/main.yaml", GUESTS + new)
    [problem] = hotel.check().diagnostics
    assert (problem.node, problem.field) == ("fit", "target")
    assert "not found" in problem.message


def test_a_metric_guards_a_clustering(hotel: Folder) -> None:
    checked = GUESTS.replace("transforms:\n", "  m: {checks: [{metric: {name: silhouette, min: 0.99}}]}\ntransforms:\n")
    hotel.write("flows/main.yaml", checked + clusters())
    assert hotel.check().diagnostics == []
    hotel.build(["m"])
    assert "m" not in hotel.local().current()


@pytest.mark.parametrize("transform", [clusters(), anomalies()])
def test_new_rows_are_compared_with_what_the_model_learned_from(hotel: Folder, transform: str) -> None:
    path = hotel.root / "data/guests.parquet"
    pl.read_parquet(path).with_columns(nights=pl.col("nights") + 30).write_parquet(hotel.root / "data/later.parquet")
    checks = "  later: {connection: files, path: later.parquet}\n  p: {checks: [{drift: {against: m}}]}\ntransforms:\n"
    score = SCORE.replace("data: guests", "data: later")
    kept = GUESTS.replace("guests.parquet", "guests.parquet, stored: true").replace("transforms:\n", checks)
    hotel.write("flows/main.yaml", kept + transform + score)
    assert hotel.check().diagnostics == []
    hotel.build(["m"])
    results = plan_run(hotel.workspace(), hotel.plan(["p"]), publish=hotel.local().publish)
    assert "nights has PSI" in str(results[-1])


def test_a_rule_can_clear_a_strange_row(hotel: Folder) -> None:
    rule = "}, overrides: [{when: price > 0, prediction: false, name: known}]}"
    hotel.write("flows/main.yaml", GUESTS + anomalies() + SCORE.replace("}}", rule))
    assert hotel.check().diagnostics == []
    hotel.build(["m"])
    hotel.build(["p"])
    scored = hotel.frame("p").collect()
    assert scored["prediction"].any() is False
    assert set(scored["override"]) == {"known"}
    # The score stays as the model gave it.
    assert scored["score"].max() > scored["score"].min()


def test_a_single_group_is_no_clustering(hotel: Folder) -> None:
    random = np.random.default_rng(0)
    cloud = pl.DataFrame({"guest": range(500), "a": random.normal(size=500), "b": random.normal(size=500)})
    cloud.write_parquet(hotel.root / "data/guests.parquet")
    hotel.write("flows/main.yaml", GUESTS + clusters(f"{FIELDS}, algorithm: bayesian_mixture"))
    results = plan_run(hotel.workspace(), hotel.plan(["m"]), publish=hotel.local().publish)
    assert results[-1].error.startswith("The rows are one single group")


def test_a_function_may_return_a_model_without_a_target(hotel: Folder) -> None:
    code = """
import polars as pl
from sklearn.cluster import KMeans

import datenstrecke as ds


def group(guests: pl.DataFrame) -> ds.Model:
    features = ["nights", "price"]
    return ds.Model(KMeans(3, random_state=0).fit(guests.select(features)), features)
"""
    hotel.write("steps/__init__.py", "")
    hotel.write("steps/guests.py", code)
    step = "  find: {type: python, function: 'steps.guests:group', inputs: {guests: guests}, outputs: {model: m}}\n"
    hotel.write("flows/main.yaml", GUESTS + step + SCORE)
    assert set(hotel.build().values()) <= {"built", "inlined"}
    assert set(hotel.frame("p").collect()["prediction"]) == {"Cluster 1", "Cluster 2", "Cluster 3"}
