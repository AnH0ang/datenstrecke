from datetime import date

import polars as pl
from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.tests.utils import build, statuses
from datenstrecke.users.tests.factories import UserFactory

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
    assert repositories.file_read(folder_of("shop"), "work", "flows/model.yaml")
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


UNLABELED = """\
datasets:
  people: {connection: files, path: people.parquet}
transforms:
  group:
    type: train_clusters
    inputs: {data: people}
    outputs: {model: groups}
    clusters: 2
    names: {1: Savers}
  watch:
    type: train_anomalies
    inputs: {data: people}
    outputs: {model: oddities}
    share: 0.02
"""


def test_a_model_without_a_target_says_what_it_found(shop, owner, inline, client_of):
    rows = pl.DataFrame({"spend": [float(i % 10) for i in range(200)] + [500.0 + i % 10 for i in range(100)]})
    rows.with_columns(plan=pl.lit("free")).write_parquet(shop.data_folder / "files/people.parquet")
    file = FileWrite(path="flows/model.yaml", content=UNLABELED, base_hash=None)
    commit_create(project=shop, branch="work", message="Add models", files=[file], actor=owner)
    build(shop, owner, inline, targets=["groups", "oddities"])
    client = client_of(owner)

    def ask(name, node, *place, **values):
        address = reverse(f"api:registry:{name}", args=["shop", node, *place], query={"env": "work", **values})
        return client.get(address).json()

    (version,) = ask("model-get", "groups")["versions"]
    assert (version["task"], version["target"], version["classes"]) == ("clustering", "", ["Savers", "Cluster 2"])
    assert next(iter(version["metrics"])) == "silhouette"
    own = version["snapshot"]["fingerprint"]
    found = ask("model-training-get", "groups", fingerprint=own)
    assert found["anomalies"] is None
    assert [item["rows"] for item in found["clusters"]["clusters"]] == [200, 100]
    # The plan is the same for everybody.
    assert [item["feature"] for item in found["clusters"]["traits"]] == ["spend"]
    assert "clusters_sort" in ask("model-code-get", "groups", fingerprint=own)["code"]
    card = ask("model-card-export", "groups", own)["markdown"]
    assert "| Finds | clusters, which are groups of similar rows |" in card
    assert "Predicts" not in card
    assert "Classes" not in card
    assert "| Savers | 200 | 0.9" in card
    assert "spend 4.5, else 504.5" in card
    refused = ask("model-strangest-list", "groups", own)
    assert refused["errors"][0]["detail"].startswith("groups gives no score to a row")

    (version,) = ask("model-get", "oddities")["versions"]
    own = version["snapshot"]["fingerprint"]
    assert (
        ask("model-training-get", "oddities", fingerprint=own)["anomalies"]["rows"] == version["metrics"]["anomalies"]
    )
    strangest = ask("model-strangest-list", "oddities", own, limit=3)
    assert (strangest["total"], len(strangest["rows"])) == (300, 3)
    assert strangest["rows"][0]["reasons"][0]["feature"] == "spend"


SERIES = """\
datasets:
  sales: {connection: files, path: sales.parquet}
transforms:
  learn:
    type: train_forecast
    inputs: {data: sales}
    outputs: {model: ahead}
    target: amount
    time: day
    series: [shop]
    horizon: 7
    known: [offer]
    algorithms: [linear]
  judge:
    type: evaluate
    inputs: {model: ahead, data: sales}
    outputs: {evaluation: weeks}
"""


def test_a_forecast_is_drawn_for_whoever_may_see_rows(shop, owner, inline, client_of):
    days = pl.date_range(date(2026, 1, 1), date(2026, 3, 31), eager=True).alias("day").to_frame()
    rows = days.join(pl.DataFrame({"shop": ["harbour", "mall"], "size": [10.0, 100.0]}), how="cross")
    rows = rows.with_columns(offer=pl.col("day").dt.day() % 9 == 0)
    amount = pl.col("size") * (1 + 0.5 * (pl.col("day").dt.weekday() >= 6) + 0.4 * pl.col("offer"))
    rows.with_columns(amount=amount).drop("size").write_parquet(shop.data_folder / "files/sales.parquet")
    file = FileWrite(path="flows/model.yaml", content=SERIES, base_hash=None)
    commit_create(project=shop, branch="work", message="Look ahead", files=[file], actor=owner)
    build(shop, owner, inline, targets=["ahead", "weeks"])

    def address(name, *place, **values):
        return reverse(f"api:registry:{name}", args=["shop", *place], query={"env": "work", **values})

    viewer = UserFactory()
    BindingFactory(user=viewer, role_name="viewer", project=shop)
    client, watching = client_of(owner), client_of(viewer)
    (version,) = client.get(address("model-get", "ahead")).json()["versions"]
    assert (version["task"], version["target"]) == ("forecasting", "amount")
    own = version["snapshot"]["fingerprint"]
    found = client.get(address("model-training-get", "ahead", fingerprint=own)).json()["forecast"]
    assert (found["every"], found["horizon"], found["count"], found["assumed"]) == ("day", 7, 2, ["offer"])
    assert [line["key"] for line in found["lines"]] == [["mall"], ["harbour"]]
    assert found["times"][found["ahead"]] == "2026-04-01"

    planned = {"key": ["mall"], "plans": {"offer": [True] * 7}}
    answer = client.post(address("model-forecast", "ahead", own), planned, format="json").json()
    later = slice(answer["ahead"], None)
    pairs = list(zip(answer["predicted"][later], answer["usual"][later], strict=True))
    assert len(pairs) == 7
    assert max(new - old for new, old in pairs) > 20
    assert answer["known"][0]["values"] == [True] * 7
    wrong = client.post(address("model-forecast", "ahead", own), {"key": ["kiosk"]}, format="json").json()
    assert wrong["errors"][0]["detail"] == "The version has seen no series kiosk"
    card = client.get(address("model-card-export", "ahead", own)).json()["markdown"]
    assert "| Forecasts | amount, the next 7 days, for each shop |" in card
    assert "Training(" in client.get(address("model-code-get", "ahead", fingerprint=own)).json()["code"]

    # A viewer sees how good it is, but no value of a shop.
    hidden = watching.get(address("model-training-get", "ahead", fingerprint=own)).json()["forecast"]
    assert (hidden["lines"], hidden["scores"], hidden["windows"]) == ([], [], found["windows"])
    assert watching.post(address("model-forecast", "ahead", own), planned, format="json").status_code == 403
    judged = Snapshot.objects.get(project=shop, node="weeks").fingerprint
    for whose, lines in ((client, 2), (watching, 0)):
        report = whose.get(address("evaluation-get", "weeks", judged)).json()["report"]
        assert len(report["forecast"]["lines"]) == lines
        detail = whose.get(reverse("api:runs:node-get", args=["shop", "weeks"], query={"env": "work"})).json()
        assert len(detail["report"]["forecast"]["lines"]) == lines
