import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from datenstrecke.client import Client
from datenstrecke.learning.model import Model, ModelManifest
from datenstrecke.tracking import Tracker
from tests.churn import churn_seed

ROOT = Path(__file__).parents[2]
PROGRAM = os.environ.get("DATENSTRECKE_PROGRAM", str(ROOT / "target/debug/datenstrecke"))
"""The command line that is tested. `cargo build --workspace` makes it."""
# The program runs the code of a project with the Python and the package that are tested.
os.environ |= {"DATENSTRECKE_PYTHON": sys.executable, "PYTHONPATH": str(ROOT / "python")}
DAY = "2026-12-26"
MANIFEST = "version: 2\nproject: shop\n"


class Folder:
    """A project folder with short names for what tests do. Everything goes through the real program."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)

    def replace(self, path: str, old: str, new: str) -> None:
        text = (self.root / path).read_text()
        assert old in text
        (self.root / path).write_text(text.replace(old, new))

    def run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([PROGRAM, *arguments, "-C", str(self.root)], capture_output=True, text=True, check=False)

    def told(self, *arguments: str, env: str = "dev", day: str = DAY) -> Any:
        """What a command prints as JSON."""
        ended = self.run(*arguments, "--json", "--env", env, "--date", day)
        assert ended.stdout, ended.stderr
        return json.loads(ended.stdout)

    def check(self) -> dict[str, Any]:
        """`diagnostics`, `schemas` and `ops`."""
        return self.told("check")

    def problems(self) -> list[tuple[str, str]]:
        """The field and the message of each diagnostic."""
        return [(found["field"], found["message"]) for found in self.check()["diagnostics"]]

    def plan(self, *targets: str, **options: str) -> dict[str, Any]:
        return self.told("plan", *targets, **options)

    def reasons(self, *targets: str) -> dict[str, tuple[str, str]]:
        """What a build would do with each step, and why."""
        return {step["node"]: (step["action"], step["reason"]) for step in self.plan(*targets)["steps"]}

    def export(self, node: str) -> str:
        """The Python code of a transform or of a model."""
        ended = self.run("export", node, "--date", DAY)
        assert ended.returncode == 0, ended.stderr
        return ended.stdout

    def build(self, *targets: str, approve: str = "", force: bool = False, **options: str) -> dict[str, dict[str, Any]]:
        """The result of each step by its name."""
        more = [*(["--approve", approve] if approve else []), *(["--force"] if force else [])]
        return {result["node"]: result for result in self.told("build", *targets, *more, **options)}

    def statuses(self, *targets: str, **options: Any) -> dict[str, str]:
        return {node: result["status"] for node, result in self.build(*targets, **options).items()}

    def manifest(self, dataset: str, env: str = "dev") -> dict[str, Any]:
        """Of the current snapshot."""
        return json.loads((self.snapshot(dataset, env) / "manifest.json").read_text())

    def snapshot(self, dataset: str, env: str = "dev") -> Path:
        current = json.loads((self.root / ".datenstrecke/pointers" / f"{env}.json").read_text())
        return self.root / ".datenstrecke/store" / self.root.name / dataset / current[dataset]

    def frame(self, dataset: str, env: str = "dev") -> pl.DataFrame:
        """The rows of the current snapshot."""
        return pl.read_parquet(self.snapshot(dataset, env) / self.manifest(dataset, env)["output"]["file"])

    def model(self, dataset: str) -> Model:
        """The current version, as a step would get it."""
        manifest, sample = self.manifest(dataset), self.snapshot(dataset) / "sample.parquet"
        return self.tracker().model_load(
            ModelManifest.model_validate(manifest["model"]),
            manifest["metrics"],
            pl.read_parquet(sample) if sample.exists() else None,
        )

    def tracker(self) -> Tracker:
        return Tracker.local(self.root / ".datenstrecke/mlflow")


@pytest.fixture
def shop(tmp_path: Path) -> Folder:
    """Two small files to read and no flow."""
    folder = Folder(tmp_path / "shop")
    folder.write("datenstrecke.yaml", MANIFEST)
    folder.write("connections.yaml", "files: {type: local, root: data}\n")
    (folder.root / "data").mkdir()
    orders = {"id": [1, 2, 3, 4], "kind": ["a", "b", "a", None], "amount": [10.0, 20.0, 30.0, 40.0]}
    pl.DataFrame(orders).write_parquet(folder.root / "data/orders.parquet")
    pl.DataFrame({"kind": ["a", "b"], "label": ["Apple", "Bread"]}).write_csv(folder.root / "data/kinds.csv")
    return folder


@pytest.fixture(scope="session")
def mlflow_empty(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The folder of an MLflow without runs. To create its database takes a second, and to copy it nothing."""
    folder = tmp_path_factory.mktemp("mlflow")
    Tracker.local(folder).connect().search_experiments()
    return folder


LAB_ROWS = pl.DataFrame(
    {
        "x": [float(i % 40) for i in range(400)],
        "g": [("a", "b", "c")[i % 3] for i in range(400)],
        "ok": [(i % 40) > 20 for i in range(400)],
        "level": [("low", "mid", "high")[min((i % 40) // 14, 2)] for i in range(400)],
        "y": [2.0 * (i % 40) + (i % 3) for i in range(400)],
    }
)
"""Rows to learn from: `ok` and `level` follow from `x`, and `y` nearly does."""


@pytest.fixture
def lab(shop: Folder, mlflow_empty: Path) -> Folder:
    """A folder with `LAB_ROWS` to learn from."""
    shutil.copytree(mlflow_empty, shop.root / ".datenstrecke/mlflow")
    LAB_ROWS.write_parquet(shop.root / "data/lab.parquet")
    return shop


@pytest.fixture(scope="session")
def built_example(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """The churn example, built once with fewer customers. Tests must not change it."""
    root = tmp_path_factory.mktemp("example") / "churn"
    left_out = shutil.ignore_patterns("data", ".datenstrecke", ".venv")
    shutil.copytree(ROOT / "examples/churn", root, ignore=left_out)
    churn_seed(root / "data/lake", customers=1_500)
    folder = Folder(root)
    assert set(folder.statuses().values()) <= {"built", "inlined"}
    return folder


@pytest.fixture
def fresh_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """`ds.dataset()` and `ds.model()` start the program that is tested, and know no server."""
    for name in ("DATENSTRECKE_URL", "DATENSTRECKE_TOKEN", "DATENSTRECKE_PROJECT", "DATENSTRECKE_ENV"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("datenstrecke.program.NAME", PROGRAM)
    Client.open.cache_clear()
    yield
    Client.open.cache_clear()


LAB = "datasets:\n  lab: {connection: files, path: lab.parquet}\ntransforms:\n"
SCORE = "  score: {type: predict, inputs: {model: m, data: lab}, outputs: {data: p}}\n"


def train(lab: Folder, body: str, *others: str) -> dict[str, Any]:
    """Builds the model `m` and `others` from the transforms in `body`, and gives the manifest of the model."""
    lab.write("flows/main.yaml", LAB + body)
    results = lab.build("m", *others)
    assert {result["status"] for result in results.values()} <= {"built", "inlined"}, results
    return lab.manifest("m")
