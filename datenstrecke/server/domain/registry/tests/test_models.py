import polars as pl
import pytest

from datenstrecke.server.domain.projects.schemas import FileWrite
from datenstrecke.server.domain.projects.services.commits import commit_create
from datenstrecke.server.domain.registry.services import questions
from datenstrecke.server.tests.client import got, posted, problem
from datenstrecke.server.tests.work import build, statuses

FLOW = """\
datasets:
  people: {connection: files, path: people.parquet}
transforms:
  fit:
    type: train
    inputs: {data: people}
    outputs: {model: m}
    target: leaves
    estimator: sklearn.tree.DecisionTreeClassifier
    params: {max_depth: 3}
"""
MODEL = "/projects/shop/models"


@pytest.fixture
def asked(monkeypatch):
    """The questions that would have gone to a worker."""
    found = []

    async def task_run(session, project, environment, task, **values):
        found.append(values)
        return {"already": True, "found": [], "total": 0, "tree": None}

    monkeypatch.setattr(questions, "task_run", task_run)
    return found


def version(snapshot, part):
    return f"{MODEL}/{snapshot.node}/versions/{snapshot.fingerprint}/{part}?env=work"


async def test_a_model_with_its_versions_and_reports(shop, owner, client_of, make):
    client, model = await client_of(owner), await make.model(shop)
    evaluation = await make.evaluation(model)
    found = await got(client, f"{MODEL}/{model.node}?env=work")
    (only,) = found["versions"]
    assert (found["card"]["purpose"], only["classes"], only["tags"]) == ("", ["False", "True"], [])
    assert (only["warnings"][0]["code"], only["importance"]) == ("few_rows", [["age", 0.6]])
    # A version from before forms existed knows its features and their types.
    assert only["inputs"][0] == {
        "name": "age", "type": "Int64", "typical": None, "min": None, "max": None, "choices": [],
    }  # fmt: skip
    (measured,) = only["evaluations"]
    assert (list(measured["metrics"]), "report" in measured) == (["roc_auc", "profit"], False)
    address = f"/projects/shop/evaluations/evaluation/{evaluation.fingerprint}?env=work"
    assert (await got(client, address))["report"]["losses"][0]["feature"] == "age"
    assert (await client.get(address.replace(evaluation.fingerprint, "f0"))).status_code == 404


async def test_notes_and_cards_are_written(shop, owner, client_of, make):
    client, model = await client_of(owner), await make.model(shop)
    note = await posted(client, version(model, "note"), text="Good", tags=["eu"])
    assert (note["text"], note["tags"], note["editor"]) == ("Good", ["eu"], "Olga")
    card = await posted(client, f"{MODEL}/{model.node}/card", purpose="Whom to call", limitations="", contact="")
    assert (card["purpose"], card["editor"]) == ("Whom to call", "Olga")
    long = await client.post(f"{MODEL}/{model.node}/card", json={"purpose": "", "contact": "x" * 201})
    assert long.status_code == 400
    text = (await got(client, version(model, "card")))["markdown"]
    assert "Whom to call" in text
    assert "Good" in text


async def test_a_question_names_the_version_and_not_the_current_one(shop, owner, client_of, make, asked):
    client, model = await client_of(owner), await make.model(shop)
    assert await got(client, version(model, "tree") + "&number=2") == {"total": 0, "tree": None}
    assert asked[0]["question"] == {
        "type": "tree", "node": "churn_model", "fingerprint": model.fingerprint, "number": 2, "depth": 4,
    }  # fmt: skip
    wish = version(model, "counterfactuals")
    assert (await posted(client, wish, row={}, outcome="True"))["already"]
    assert problem(await client.post(wish, json={"row": {}})) == (400, "no_wish")
    assert len(asked) == 2


async def test_seeing_rows_takes_the_scope_for_rows(shop, client_of, make, asked):
    client, model = await client_of(await make.member(shop, "viewer")), await make.model(shop)
    evaluation = await make.evaluation(model)
    assert (await client.get(version(model, "tree"))).status_code == 200
    rows = f"/projects/shop/evaluations/evaluation/{evaluation.fingerprint}/rows?env=work"
    for address, body in (
        (rows, {}),
        (version(model, "counterfactuals"), {"row": {}}),
        (version(model, "note"), {"text": "", "tags": []}),
    ):
        assert (await client.post(address, json=body)).status_code == 403
    assert len(asked) == 1


async def test_a_trained_model_answers_every_question(shop, owner, inline, client_of, db_session):
    rows = pl.DataFrame({"spend": [float(i % 100) for i in range(300)], "plan": ["free", "pro", "pro"] * 100})
    rows = rows.with_columns(leaves=pl.col("spend") < 40)
    rows.write_parquet(shop.data_folder / "files/people.parquet")
    files = [FileWrite("flows/model.yaml", FLOW)]
    await commit_create(shop, branch="work", message="Add a model", files=files, actor=owner)
    run = await build(db_session, shop, owner, inline, targets=["m"])
    assert await statuses(db_session, run) == {"people": "inlined", "fit": "built"}

    client = await client_of(owner)
    (only,) = (await got(client, f"{MODEL}/m?env=work"))["versions"]
    assert [item["typical"] for item in only["inputs"]] == [50, "pro"]
    own, row = only["snapshot"]["fingerprint"], {"spend": 10, "plan": "pro"}
    address = f"{MODEL}/m/versions/{own}"
    score = await posted(client, f"{address}/score?env=work", row=row)
    assert (score["prediction"], score["reasons"][0]["feature"]) == (True, "spend")
    changes = await posted(client, f"{address}/counterfactuals?env=work", row=row, outcome="False")
    assert changes["found"][0]["changes"] == [{"feature": "spend", "before": 10, "after": 40}]
    wrong = (await client.post(f"{address}/score?env=work", json={"row": {"spend": "much"}})).json()
    assert wrong["errors"][0]["detail"] == "much is no value for spend, which is Float64"
    tree = (await got(client, f"{address}/tree?env=work"))["tree"]
    assert tree["nodes"][1]["rule"] == "spend ≤ 39.5"
    assert await posted(client, f"{MODEL}/m/pointer?env=work", fingerprint=own)
    training = await got(client, f"{MODEL}/m/training?env=work&fingerprint={own}")
    assert (training["metric"], training["leaderboard"]) == (next(iter(only["metrics"])), [])
    assert "DecisionTreeClassifier" in (await got(client, f"{MODEL}/m/code?env=work&fingerprint={own}"))["code"]
