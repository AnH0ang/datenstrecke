"""`ds.dataset()` and `ds.model()` against the engine of a folder, and against a server."""

import io
from pathlib import Path

import httpx
import polars as pl
import pytest

import datenstrecke as ds
from datenstrecke.client import project_of
from datenstrecke.errors import StepError
from tests.conftest import Folder, train

pytestmark = pytest.mark.usefixtures("fresh_client")


def test_a_notebook_in_a_folder_reads_its_snapshots(shop: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    shop.write(
        "flows/main.yaml",
        """\
datasets:
  orders: {connection: files, path: orders.parquet}
transforms:
  keep: {type: filter, inputs: {data: orders}, outputs: {data: large}, where: amount > 15}
""",
    )
    assert shop.statuses("large")["keep"] == "built", shop.check()
    monkeypatch.chdir(shop.root)
    assert ds.dataset("large").select("id").collect()["id"].to_list() == [2, 3, 4]
    with pytest.raises(StepError, match=r"orders has no snapshot in dev\. Build it first"):
        ds.dataset("orders")


def test_a_model_comes_with_what_it_needs(lab: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    train(
        lab,
        """\
  fit:
    type: train
    inputs: {data: lab}
    outputs: {model: m}
    target: ok
    features: [x]
    estimator: sklearn.tree.DecisionTreeClassifier
""",
    )
    monkeypatch.chdir(lab.root)
    model = ds.model("m")
    assert model.predict(pl.DataFrame({"x": [1.0, 39.0]}))["prediction"].to_list() == [False, True]
    assert model.metrics["accuracy"] == 1


def test_a_server_is_asked_with_a_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    rows, asked = io.BytesIO(), []
    pl.DataFrame({"a": [1, 2]}).write_parquet(rows)

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append((request.url.path, request.url.params.get("env"), request.headers["Authorization"]))
        if request.url.path.endswith("/projects"):
            return httpx.Response(200, json={"projects": [{"slug": "churn"}]})
        if "missing" in request.url.path:
            return httpx.Response(422, json={"code": "no_snapshot", "message": "missing has no rows in prod"})
        return httpx.Response(200, content=rows.getvalue(), headers={"ETag": '"abc"'})

    transport = httpx.MockTransport(answer)
    monkeypatch.setattr(httpx, "get", lambda url, **options: httpx.Client(transport=transport).get(url, **options))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda _, request: transport.handle_request(request))
    monkeypatch.setenv("DATENSTRECKE_URL", "https://example.com/")
    monkeypatch.setenv("DATENSTRECKE_TOKEN", "dst_x")
    monkeypatch.setenv("DATENSTRECKE_ENV", "prod")
    assert ds.dataset("features").collect()["a"].to_list() == [1, 2]
    with pytest.raises(StepError, match="missing has no rows in prod"):
        ds.dataset("missing")
    assert asked[:2] == [
        ("/api/v1/projects", None, "Bearer dst_x"),
        ("/api/v1/projects/churn/nodes/features/data", "prod", "Bearer dst_x"),
    ]
    monkeypatch.setenv("DATENSTRECKE_PROJECT", "other")
    assert project_of("https://example.com", "dst_x") == "other"
