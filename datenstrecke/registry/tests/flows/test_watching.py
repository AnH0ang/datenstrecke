"""A model that scores rows, and what the pages about it ask the server."""

import io

import polars as pl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from datenstrecke.integrations.store import store_open
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.registry.services import questions
from datenstrecke.runs.tests.utils import build, statuses

FLOW = """\
datasets:
  people: {connection: files, path: people.parquet, stored: true}
  today: {connection: files, path: today.parquet, stored: true}
  scores:
    checks:
      - drift: {against: m, max_psi: 0.5}
        severity: warn
  quality:
    checks:
      - metric: {name: accuracy, min: 0.5, warn: {min: 0.9}}
transforms:
  fit:
    type: train
    inputs: {data: people}
    outputs: {model: m}
    target: leaves
    estimator: sklearn.tree.DecisionTreeClassifier
    params: {max_depth: 3}
  fit_other:
    type: train
    inputs: {data: people}
    outputs: {model: other}
    target: leaves
    features: [plan]
    estimator: sklearn.linear_model.LogisticRegression
  score:
    type: predict
    inputs: {model: m, data: today}
    outputs: {data: scores}
  measure:
    type: evaluate
    inputs: {model: m, data: people}
    outputs: {evaluation: quality}
"""


def people(shift: float = 0) -> pl.DataFrame:
    rows = pl.DataFrame({"spend": [float(i % 100) for i in range(300)], "plan": ["free", "pro", "pro"] * 100})
    return rows.with_columns(pl.col("spend") + shift, leaves=pl.col("spend") < 40)


def test_a_model_is_watched_while_it_scores(shop, owner, inline, client_of, monkeypatch):
    folder = shop.data_folder / "files"
    people().write_parquet(folder / "people.parquet")
    people(shift=50).drop("leaves").write_parquet(folder / "today.parquet")
    file = FileWrite(path="flows/model.yaml", content=FLOW, base_hash=None)
    commit_create(project=shop, branch="work", message="Add a model", files=[file], actor=owner)
    run = build(shop, owner, inline, targets=["scores", "quality", "other"])
    assert set(statuses(run).values()) == {"built"}
    client = client_of(owner)

    def address(name, *names, **query):
        return reverse(f"api:registry:{name}", args=["shop", *names], query={"env": "work", **query})

    (scores,) = client.get(address("model-drift-list", "m")).json()["datasets"]
    (scored,) = scores["builds"]
    assert (scores["node"], scores["checked"]) == ("scores", True)
    assert (scored["version"], scored["status"], scored["rows"], scored["kept"]) == ("1", "warned", 300, True)
    assert {column["name"]: column["status"] for column in scored["columns"]} == {"spend": "failed", "plan": "passed"}
    assert 0 <= scored["averages"]["probability"] <= 1

    drift = client.get(address("model-drift-get", "m", "scores", scored["fingerprint"])).json()
    assert (drift["checked"], drift["rows"]) == (True, {"before": 300, "after": 300})
    assert [(item["name"], item["status"], len(item["bars"])) for item in drift["columns"]] == [
        ("spend", "failed", 16), ("plan", "passed", 2),
    ]  # fmt: skip
    assert drift["predictions"]["source"] == "people"
    assert [item["name"] for item in drift["predictions"]["columns"]] == ["probability"]

    (quality,) = client.get(address("model-quality-list", "m")).json()["evaluations"]
    (measured,) = quality["builds"]
    assert (quality["recorded"], measured["version"], measured["rows"], measured["status"]) == (
        False,
        "1",
        300,
        "passed",
    )
    assert measured["metrics"]["accuracy"] == 1
    (bound,) = measured["bounds"]
    assert (bound["metric"], bound["min"], bound["warn_min"], bound["max"]) == ("accuracy", 0.5, 0.9, None)

    def current(node):
        versions = client.get(address("model-get", node)).json()["versions"]
        return {"node": node, "fingerprint": versions[0]["snapshot"]["fingerprint"]}

    versions = [current("m"), current("other")]
    compare = address("evaluation-compare", "quality", measured["fingerprint"])
    found = client.post(compare, {"versions": versions}, format="json").json()
    assert (found["source"], found["rows"]) == ("people", 300)
    first, second = found["models"]
    assert first["metrics"]["accuracy"] == 1 > second["metrics"]["accuracy"]
    assert "roc" in first["curves"]["True"]
    alone = client.post(compare, {"versions": versions[:1]}, format="json")
    assert alone.status_code == 400
    unknown = client.post(compare, {"versions": [versions[0], {"node": "m", "fingerprint": "f0"}]}, format="json")
    assert unknown.status_code == 404

    own = versions[0]["fingerprint"]
    pair = client.get(address("model-together-get", "m", own, first="spend", second="plan")).json()
    assert pair["values"][1] == ["free", "pro"]
    assert pair["average"]["True"][0][0] == 1

    def upload(name, content):
        sent = {"file": SimpleUploadedFile(name, content)}
        return client.post(address("model-file-score", "m", own), sent, format="multipart")

    answer = upload("Kunden Süd.csv", b"plan;spend;id\nfree;10;7\npro;90;8\n")
    assert answer.headers["Content-Disposition"] == "attachment; filename*=utf-8''Kunden%20S%C3%BCd-scored.csv"
    # Whoever sent semicolons can read them.
    rows = pl.read_csv(answer.content, separator=";")
    assert (rows["id"].to_list(), rows["prediction"].to_list()) == ([7, 8], [True, False])
    parquet, sheet = io.BytesIO(), io.BytesIO()
    people().head(3).write_parquet(parquet)
    people().head(3).write_excel(sheet)
    assert pl.read_parquet(upload("a.parquet", parquet.getvalue()).content)["probability"].to_list() == [1, 1, 1]
    assert pl.read_excel(upload("a.xlsx", sheet.getvalue()).content, engine="openpyxl").height == 3
    missing = upload("a.csv", b"plan\nfree\n").json()["errors"][0]["detail"]
    assert missing == "The model needs the columns spend, which are not in the file"
    assert upload("a.txt", b"plan\n").json()["errors"][0]["code"] == "unknown_file_type"
    monkeypatch.setattr(questions, "LARGEST", 10)
    assert upload("a.csv", b"plan;spend\nfree;10\n").json()["errors"][0]["code"] == "too_large"
    # Nothing of it stays, also when it failed.
    store = store_open(folder_of("shop"))
    assert store.files.glob(f"{store.root}/.server/uploads/*") == []
