import polars as pl
from django.urls import reverse

from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.runs.tests.utils import build, statuses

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


def test_a_trained_model_answers_every_question(shop, owner, inline, client_of):
    rows = pl.DataFrame({"spend": [float(i % 100) for i in range(300)], "plan": ["free", "pro", "pro"] * 100})
    rows = rows.with_columns(leaves=pl.col("spend") < 40)
    rows.write_parquet(shop.data_folder / "files/people.parquet")
    file = FileWrite(path="flows/model.yaml", content=FLOW, base_hash=None)
    commit_create(project=shop, branch="work", message="Add a model", files=[file], actor=owner)
    assert repositories.file_read("shop", "work", "flows/model.yaml")
    assert statuses(build(shop, owner, inline, targets=["m"])) == {"people": "inlined", "fit": "built"}

    client = client_of(owner)
    model = client.get(reverse("api:registry:model-get", args=["shop", "m"], query={"env": "work"})).json()
    (version,) = model["versions"]
    assert [item["typical"] for item in version["inputs"]] == [50, "pro"]

    def ask(name, node, fingerprint, body):
        address = reverse(f"api:registry:{name}", args=["shop", node, fingerprint], query={"env": "work"})
        return client.post(address, body, format="json").json()

    own, row = version["snapshot"]["fingerprint"], {"spend": 10, "plan": "pro"}
    score = ask("model-score", "m", own, {"row": row})
    assert (score["prediction"], score["reasons"][0]["feature"]) == (True, "spend")
    changes = ask("model-counterfactual-list", "m", own, {"row": row, "outcome": "False"})
    assert changes["found"][0]["changes"] == [{"feature": "spend", "before": 10, "after": 40}]
    wrong = ask("model-score", "m", own, {"row": {"spend": "much"}})
    assert wrong["errors"][0]["detail"] == "much is no value for spend, which is Float64"
    address = reverse("api:registry:model-tree-get", args=["shop", "m", own], query={"env": "work"})
    assert client.get(address).json()["tree"]["nodes"][1]["rule"] == "spend ≤ 39.5"
