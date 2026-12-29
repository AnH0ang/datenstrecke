import shutil
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.engine.check import Checked, project_check
from datenstrecke.engine.executor import plan_run
from datenstrecke.engine.loading import project_load
from datenstrecke.engine.local import LocalProject
from datenstrecke.engine.plan import Plan, plan_create
from datenstrecke.engine.project import Project
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.templates.bakery_data import bakery_seed
from datenstrecke.engine.templates.bikeshare_data import bikeshare_seed
from datenstrecke.engine.templates.churn_data import churn_seed
from datenstrecke.engine.tracking import Tracker
from datenstrecke.engine.workspace import Workspace

EXAMPLES = Path(__file__).parents[3] / "examples"
DAY = date(2026, 12, 26)
MANIFEST = "version: 2\nproject: shop\n"


class Folder:
    """A project folder with short names for what tests do."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)

    def replace(self, path: str, old: str, new: str) -> None:
        text = (self.root / path).read_text()
        assert old in text
        (self.root / path).write_text(text.replace(old, new))

    def local(self, env: str = "dev") -> LocalProject:
        return LocalProject(self.root, env)

    def project(self) -> Project:
        return self.local().load()

    def workspace(self, day: date = DAY, env: str = "dev") -> Workspace:
        return self.local(env).workspace(day)

    def check(self) -> Checked:
        return project_check(self.workspace())

    def plan(self, targets: list[str] | None = None, day: date = DAY, env: str = "dev", force: bool = False) -> Plan:
        return plan_create(self.workspace(day, env), targets or [], force=force)

    def actions(self, targets: list[str] | None = None, **options: object) -> dict[str, str]:
        return {step.node: step.action for step in self.plan(targets, **options).steps}  # type: ignore[arg-type]

    def frame(self, dataset: str) -> pl.LazyFrame:
        """The rows of a dataset, as the newest definitions give them."""
        return self.workspace().under(self.plan([dataset]).fingerprints()).frame(dataset)

    def build(
        self, targets: list[str] | None = None, *, approved: frozenset[str] = frozenset(), **options: object
    ) -> dict[str, str]:
        plan = self.plan(targets, **options)  # type: ignore[arg-type]
        workspace = self.workspace(plan.run_date, plan.environment)
        results = plan_run(workspace, plan, publish=self.local(plan.environment).publish, approved=approved)
        return {result.node: result.status for result in results}


@pytest.fixture
def shop(tmp_path: Path) -> Folder:
    """Two small files to read and no flow."""
    folder = Folder(tmp_path / "shop")
    folder.write("datenstrecke.yaml", MANIFEST)
    folder.write("connections.yaml", "files: {type: local, root: data}\n")
    (folder.root / "data").mkdir()
    pl.DataFrame({"id": [1, 2, 3, 4], "kind": ["a", "b", "a", None], "amount": [10.0, 20.0, 30.0, 40.0]}).write_parquet(
        folder.root / "data" / "orders.parquet"
    )
    pl.DataFrame({"kind": ["a", "b"], "label": ["Apple", "Bread"]}).write_csv(folder.root / "data" / "kinds.csv")
    return folder


@pytest.fixture(scope="session")
def built_example(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """The golden project, built once with fewer customers. Tests must not change it."""
    root = tmp_path_factory.mktemp("golden") / "churn"
    shutil.copytree(EXAMPLES / "churn", root, ignore=shutil.ignore_patterns("data", ".datenstrecke", ".venv"))
    churn_seed(root / "data" / "lake", customers=1_500)
    folder = Folder(root)
    folder.statuses = folder.build()  # type: ignore[attr-defined]
    return folder


@pytest.fixture(scope="session")
def built_bikeshare(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """The example with every feature, built for prod once with less data. Tests must not change it."""
    root = tmp_path_factory.mktemp("every") / "bikeshare"
    shutil.copytree(EXAMPLES / "bikeshare", root, ignore=shutil.ignore_patterns("data", ".datenstrecke", ".venv"))
    bikeshare_seed(root / "data", root / "data", days=240, bikes=200, last=date(2026, 12, 25))
    folder = Folder(root)
    folder.statuses = folder.build(env="prod")  # type: ignore[attr-defined]
    folder.approved = folder.build(env="prod", approved=frozenset({"work_orders"}))  # type: ignore[attr-defined]
    return folder


@pytest.fixture(scope="session")
def built_bakery(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """The example that forecasts, built once with fewer shops. Tests must not change it."""
    root = tmp_path_factory.mktemp("forecasting") / "bakery"
    shutil.copytree(EXAMPLES / "bakery", root, ignore=shutil.ignore_patterns("data", ".datenstrecke", ".venv"))
    bakery_seed(root / "data", root / "data", shops=3, last=date(2026, 12, 25))
    folder = Folder(root)
    folder.statuses = folder.build()  # type: ignore[attr-defined]
    return folder


@pytest.fixture
def example(built_example: Folder, tmp_path: Path) -> Folder:
    """A private copy of the built golden project."""
    shutil.copytree(built_example.root, tmp_path / "churn")
    return Folder(tmp_path / "churn")


@pytest.fixture(scope="session")
def mlflow_empty(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The folder of an MLflow without runs. To create its database takes half a second, and to copy it nothing."""
    folder = tmp_path_factory.mktemp("mlflow")
    Tracker.local(folder).connect().search_experiments()
    return folder


@pytest.fixture
def lab(shop: Folder, mlflow_empty: Path) -> Folder:
    shutil.copytree(mlflow_empty, shop.local().state / "mlflow")
    rows = 400
    pl.DataFrame(
        {
            "x": [float(i % 40) for i in range(rows)],
            "g": [("a", "b", "c")[i % 3] for i in range(rows)],
            "ok": [(i % 40) > 20 for i in range(rows)],
            "level": [("low", "mid", "high")[min((i % 40) // 14, 2)] for i in range(rows)],
            "y": [2.0 * (i % 40) + (i % 3) for i in range(rows)],
        }
    ).write_parquet(shop.root / "data/lab.parquet")
    return shop


LAB = "datasets:\n  lab: {connection: files, path: lab.parquet}\ntransforms:\n"
SCORE = "  score: {type: predict, inputs: {model: m, data: lab}, outputs: {data: p}}\n"


def train(lab: Folder, body: str) -> Manifest:
    lab.write("flows/main.yaml", LAB + body)
    assert lab.check().diagnostics == []
    assert set(lab.build(["m"]).values()) <= {"built", "inlined"}
    manifest = lab.local().store().manifest_get("m", lab.local().current()["m"])
    assert manifest
    assert manifest.model
    return manifest


def flow(datasets: str = "", transforms: str = "", files: dict[str, str] | None = None) -> Project:
    """A project with one flow, given as the text of its datasets and of its transforms."""

    def section(name: str, text: str) -> str:
        lines = [f"  {line}" if line.strip() else line for line in text.strip("\n").splitlines()]
        return "\n".join([f"{name}:", *lines, ""]) if lines else ""

    text = section("datasets", datasets) + section("transforms", transforms)
    return project_load({"datenstrecke.yaml": MANIFEST, "flows/main.yaml": text, **(files or {})})
