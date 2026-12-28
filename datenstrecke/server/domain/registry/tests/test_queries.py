from datetime import timedelta

import pytest

from datenstrecke.engine.learning.contest import Entry
from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.registry.cards import card_text
from datenstrecke.server.domain.registry.queries import card_find, snapshot_find, versions_read
from datenstrecke.server.domain.registry.schemas import ModelCardInput
from datenstrecke.server.domain.registry.services.texts import card_set, note_set
from datenstrecke.server.domain.registry.training import notebook_text, training_read
from datenstrecke.server.lib.exceptions import ApplicationError, NotFoundError
from datenstrecke.server.tests.factories import evaluation_manifest, model_manifest


async def test_versions_come_with_what_is_known_about_them(make, db_session):
    project, moment = await make.project(), now()
    old = await make.model(project, built_at=moment - timedelta(days=1))
    new = await make.model(project, built_at=moment)
    for environment in ("work", "prod"):
        await make.pointer(old, environment)
    await make.check(await make.run(project), node=old.node, fingerprint=old.fingerprint)
    manifest = {"parts": {"inputs": {"model": old.fingerprint}}, "metrics": {}, "model": None}
    await make.snapshot(project, node="scores", kind="evaluation", manifest=manifest)

    first, second = await versions_read(db_session, project, "churn_model")
    assert (first.snapshot.fingerprint, first.environments) == (new.fingerprint, [])
    assert (first.checks, first.evaluations) == ([], [])
    assert (second.snapshot.fingerprint, second.environments) == (old.fingerprint, ["prod", "work"])
    assert (len(second.checks), [evaluation.node for evaluation in second.evaluations]) == (1, ["scores"])
    assert (second.importance, second.lock) == ([["age", 0.6]], "abc")
    assert list(second.metrics) == ["auc", "f1"]


async def test_only_models_have_versions(make, db_session):
    table = await make.snapshot()
    project = await db_session.get(m.Project, table.project_id)
    assert await versions_read(db_session, project, table.node) == []
    with pytest.raises(NotFoundError):
        await snapshot_find(db_session, project, table.node, table.fingerprint, "model")


async def test_less_of_some_metrics_is_better(make, db_session):
    manifest = model_manifest() | {"metrics": {"cost": 1.0, "accuracy": 0.8, "log_loss": 0.4}}
    manifest["model"] |= {"metric": "cost", "minimize": True}
    project = await make.project()
    await make.model(project, manifest=manifest)
    [version] = await versions_read(db_session, project, "churn_model")
    assert (version.minimized, version.estimators) == (["cost", "log_loss"], [])


async def test_an_evaluation_says_of_which_metrics_less_is_better(make, db_session):
    project = await make.project()
    model = await make.model(project)
    old, new = (evaluation_manifest(model) | {"metrics": {"accuracy": 0.8, "cost": 5.0, "log_loss": 0.4}} for _ in "ab")
    new["report"]["minimized"] = ["cost", "log_loss"]
    older, newer = await make.evaluation(model, manifest=old), await make.evaluation(model, manifest=new)
    [version] = await versions_read(db_session, project, model.node)
    found = {evaluation.fingerprint: evaluation.minimized for evaluation in version.evaluations}
    # The older one is from before a function of the project could be named.
    assert found == {older.fingerprint: ["log_loss"], newer.fingerprint: ["cost", "log_loss"]}


async def test_the_card_says_what_is_known_and_what_was_written(make, db_session):
    project, actor = await make.project(), await make.user()
    model = await make.model(project)
    assert (await card_find(db_session, project, model.node)).purpose == ""
    await make.evaluation(model)
    await note_set(db_session, model, text="Trained after the price change", tags=["spring"], actor=actor)
    await card_set(db_session, project, model.node, ModelCardInput("Whom to call", "", ""), actor=actor)
    text = await card_text(db_session, project, model.node, model.fingerprint)
    assert text.startswith("# churn_model, version 3\n\n## Purpose\n\nWhom to call\n")
    for line in (
        "| Predicts | churned, a classification |",
        "| Tags | spring |",
        "| Metric | Validation | evaluation |",
        "| roc_auc |  | 0.8 |",
        "| age | 0.21 |",
        # A value must not break the table.
        r"| a\|b | 30 | 0.7 | 0.5 |",
        "| Gets the outcome as often | 0.75 |",
        "- Only 80 rows",
        "Trained after the price change",
    ):
        assert line in text.splitlines(), line
    assert "## Checks" not in text
    with pytest.raises(NotFoundError):
        await card_text(db_session, project, model.node, "f0")


async def test_a_version_from_before_there_was_a_leaderboard(make):
    snapshot = await make.model()
    training = training_read(snapshot)
    assert (training.metric, training.minimize, training.leaderboard) == ("auc", False, [])
    model = {"uri": "", "run_id": "", "task": "classification", "target": "y", "features": []}
    snapshot.manifest = {**snapshot.manifest, "model": snapshot.manifest["model"] | model}
    with pytest.raises(ApplicationError, match="before notebooks were written"):
        notebook_text(snapshot)


async def test_metrics_come_in_the_order_in_which_people_read_them(make):
    found = Entry(name="knn", members=[], metrics={"accuracy": 0.8, "auc": 0.9, "f1": 0.7}, folds=[])
    entry = found.model_dump(mode="json")
    report = {"folds": [entry["metrics"]], "leaderboard": [entry]}
    training = training_read(await make.model(manifest=model_manifest() | {"report": report}))
    assert list(training.folds[0]) == list(training.leaderboard[0].metrics) == ["auc", "f1", "accuracy"]
