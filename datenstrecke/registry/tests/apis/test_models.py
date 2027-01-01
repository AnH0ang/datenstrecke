import pytest
from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.registry.apis import evaluations
from datenstrecke.registry.services import questions
from datenstrecke.registry.tests.factories import EvaluationFactory, ModelFactory
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def asked(monkeypatch):
    """The questions that would have gone to a worker."""
    found = []

    def task_run(**values):
        found.append(values)
        return {"already": True, "found": [], "total": 0, "tree": None}

    monkeypatch.setattr(questions, "task_run", task_run)
    return found


def address(name, snapshot, **query):
    return reverse(f"api:registry:{name}", args=["shop", snapshot.node, snapshot.fingerprint], query=query)


def test_a_model_with_its_versions_and_reports(shop, owner, client_of):
    client, model = client_of(owner), ModelFactory(project=shop)
    evaluation = EvaluationFactory(model=model)
    found = client.get(reverse("api:registry:model-get", args=["shop", model.node], query={"env": "work"})).json()
    (version,) = found["versions"]
    assert (found["card"]["purpose"], version["classes"], version["tags"]) == ("", ["False", "True"], [])
    assert version["warnings"][0]["code"] == "few_rows"
    # A version from before forms existed knows its features and their types.
    assert version["inputs"][0] == {
        "name": "age", "type": "Int64", "typical": None, "min": None, "max": None, "choices": [],
    }  # fmt: skip
    (measured,) = version["evaluations"]
    assert (list(measured["metrics"]), "report" in measured) == (["roc_auc", "profit"], False)
    report = client.get(address("evaluation-get", evaluation, env="work")).json()["report"]
    assert report["losses"][0]["feature"] == "age"


def test_notes_and_cards_are_written(shop, owner, client_of):
    client, model = client_of(owner), ModelFactory(project=shop)
    note = client.post(address("model-note-set", model), {"text": "Good", "tags": ["eu"]}, format="json").json()
    assert (note["text"], note["tags"], note["editor"]) == ("Good", ["eu"], "Olga")
    body = {"purpose": "Whom to call", "limitations": "", "contact": ""}
    card = client.post(reverse("api:registry:model-card-set", args=["shop", model.node]), body, format="json").json()
    assert (card["purpose"], card["editor"]) == ("Whom to call", "Olga")
    text = client.get(address("model-card-export", model, env="work")).json()["markdown"]
    assert "Whom to call" in text
    assert "Good" in text


def test_a_question_names_the_version_and_not_the_current_one(shop, owner, client_of, asked):
    client, model = client_of(owner), ModelFactory(project=shop)
    assert client.get(address("model-tree-get", model, env="work", number=2)).json() == {"total": 0, "tree": None}
    assert asked[0]["question"] == {
        "type": "tree", "node": "churn_model", "fingerprint": model.fingerprint, "number": 2, "depth": 4,
    }  # fmt: skip
    wish = address("model-counterfactual-list", model, env="work")
    assert client.post(wish, {"row": {}, "outcome": "True"}, format="json").json()["already"]
    refused = client.post(wish, {"row": {}}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["code"]) == (400, "no_wish")
    assert len(asked) == 2


def test_seeing_rows_takes_the_scope_for_rows(shop, client_of, asked):
    viewer = UserFactory()
    BindingFactory(user=viewer, project=shop, role_name="viewer")
    client, model = client_of(viewer), ModelFactory(project=shop)
    evaluation = EvaluationFactory(model=model)
    assert client.get(address("model-tree-get", model, env="work")).status_code == 200
    for refused in (
        client.post(address("evaluation-row-list", evaluation, env="work"), {}, format="json"),
        client.post(address("model-counterfactual-list", model, env="work"), {"row": {}}, format="json"),
        client.post(address("model-note-set", model), {"text": "", "tags": []}, format="json"),
    ):
        assert refused.status_code == 403
    assert len(asked) == 1
    assert evaluations.EvaluationRowListApi.scope == "dataset:preview"
