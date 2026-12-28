import pytest
from sqlalchemy import func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.registry.schemas import ModelCardInput
from datenstrecke.server.domain.registry.services.pointers import version_promote
from datenstrecke.server.domain.registry.services.texts import card_set, note_set
from datenstrecke.server.domain.runs.services.pointers import PointerService
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import posted


@pytest.fixture
async def model(make, monkeypatch):
    """A version in a project. MLflow is not asked."""
    monkeypatch.setattr("datenstrecke.server.domain.runs.services.pointers.model_alias_set", lambda **values: None)
    project = await make.project()
    found = await make.model(project)
    found.owner = project
    return found


@pytest.fixture
def checked(make, model):
    async def call(status, severity="error", key="drift"):
        run = await make.run(model.owner, environment="prod")
        return await make.check(
            run, node=model.node, fingerprint=model.fingerprint, status=status, severity=severity, key=key
        )

    return call


async def test_a_version_is_promoted_and_audited(model, make, db_session):
    actor = await make.user()
    await version_promote(db_session, model.owner, "prod", model, actor=actor)
    pointer = await PointerService(db_session).get_one(environment="prod")
    assert (pointer.snapshot_id, pointer.moved_by_id) == (model.id, actor.id)
    entry = await db_session.scalar(select(m.AuditEntry).where(m.AuditEntry.operation == "pointer_move"))
    assert (entry.environment, entry.target) == ("prod", f"churn_model@{model.fingerprint}")


async def test_a_failed_check_holds_a_version_back(model, make, checked, db_session):
    await checked("failed")
    actor = await make.user()
    with pytest.raises(ApplicationError, match="failed a check in prod"):
        await version_promote(db_session, model.owner, "prod", model, actor=actor)
    assert await db_session.scalar(select(func.count()).select_from(m.Pointer)) == 0
    await version_promote(db_session, model.owner, "work", model, actor=actor)


async def test_a_warning_and_an_old_failure_do_not(model, make, checked, db_session):
    await checked("failed")
    await checked("passed")
    await checked("failed", severity="warn", key="rows")
    await version_promote(db_session, model.owner, "prod", model, actor=await make.user())


async def test_a_note_is_written_and_replaced(model, make, db_session):
    first, second = await make.user(), await make.user()
    note = await note_set(db_session, model, text=" Good ", tags=["Spring", "spring ", "", "eu"], actor=first)
    assert (note.text, note.tags, note.editor) == ("Good", ["spring", "eu"], first.label)
    again = await note_set(db_session, model, text="", tags=[], actor=second)
    assert (again.text, again.tags, again.editor) == ("", [], second.label)
    await db_session.delete(model)
    await db_session.commit()
    assert await db_session.scalar(select(func.count()).select_from(m.ModelNote)) == 0


async def test_a_card_is_for_a_trained_model(model, make, db_session):
    table, actor = await make.snapshot(model.owner), await make.user()
    with pytest.raises(ApplicationError, match="not a model"):
        await card_set(db_session, model.owner, table.node, ModelCardInput("Whom to call", "", "Ada"), actor=actor)
    card = await card_set(db_session, model.owner, model.node, ModelCardInput("Whom to call", "", "Ada"), actor=actor)
    assert (card.purpose, card.contact, card.editor) == ("Whom to call", "Ada", actor.label)
    await card_set(db_session, model.owner, model.node, ModelCardInput("Whom to write", "", ""), actor=actor)
    assert list(await db_session.scalars(select(m.ModelCard.purpose))) == ["Whom to write"]


async def test_the_training_code_of_a_version_is_a_file_of_the_branch(shop, owner, make, client_of):
    member = {"name": "knn", "estimator": "sklearn.neighbors.KNeighborsClassifier", "params": {"n_neighbors": 7}}
    model = {
        "uri": "models:/m/1", "version": "1", "run_id": "r", "task": "classification", "target": "ok",
        "features": ["x", "plan"], "schema_": {"x": "Float64", "plan": "String"}, "trained_on": "totals@f00",
        "metric": "f1", "recipe": {"target": "ok", "features": ["x", "plan"], "members": [member]},
    }  # fmt: skip
    snapshot = await make.model(shop, manifest={"metrics": {}, "model": model, "report": None})
    address = f"/projects/shop/models/{snapshot.node}/notebook"
    values = {"branch": "work", "fingerprint": snapshot.fingerprint, "name": "again"}
    assert await posted(await client_of(owner), address, **values) == {"path": "notebooks/again.py"}
    text, _ = repositories.file_read("shop", "work", "notebooks/again.py")
    assert 'ds.dataset("totals")' in text.replace("'", '"')
    assert "n_neighbors=7" in text
    compile(text, "again.py", "exec")
