import shutil
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.engine.expressions import Context
from datenstrecke.engine.local import LocalProject
from datenstrecke.engine.plan import Plan, plan_create
from datenstrecke.engine.project import Project, project_load
from datenstrecke.engine.templates import churn_seed
from datenstrecke.engine.workspace import Workspace

EXAMPLE = Path(__file__).parents[3] / "examples" / "churn"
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

    def context(self, day: date = DAY, env: str = "dev") -> Context:
        return self.local(env).context(self.project(), day)

    def plan(self, targets: list[str] | None = None, day: date = DAY, env: str = "dev", force: bool = False) -> Plan:
        local = self.local(env)
        return plan_create(
            project=self.project(),
            context=self.context(day, env),
            store=local.store(),
            current=local.current(),
            targets=targets or [],
            force=force,
        )

    def actions(self, targets: list[str] | None = None, **options: object) -> dict[str, str]:
        return {step.node: step.action for step in self.plan(targets, **options).steps}  # type: ignore[arg-type]

    def workspace(self, plan: Plan, limit: int | None = None) -> Workspace:
        local = self.local(plan.environment)
        context = self.context(plan.run_date, plan.environment)
        return Workspace(
            self.project(), context, local.store(), local.tracker(), plan.fingerprints(), local.current(), limit
        )

    def build(self, targets: list[str] | None = None, **options: object) -> dict[str, str]:
        from datenstrecke.engine.executor import plan_run

        plan = self.plan(targets, **options)  # type: ignore[arg-type]
        results = plan_run(self.workspace(plan), plan, publish=self.local(plan.environment).publish)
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
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns("data", ".datenstrecke", ".venv"))
    churn_seed(root / "data" / "lake", customers=1_500)
    folder = Folder(root)
    folder.statuses = folder.build()  # type: ignore[attr-defined]
    return folder


@pytest.fixture
def example(built_example: Folder, tmp_path: Path) -> Folder:
    """A private copy of the built golden project."""
    shutil.copytree(built_example.root, tmp_path / "churn")
    return Folder(tmp_path / "churn")


def flow(data: str = "", transforms: str = "", files: dict[str, str] | None = None) -> Project:
    """A project with one flow, given as the text of its data nodes and of its transforms."""

    def section(name: str, text: str) -> str:
        lines = [f"  {line}" if line.strip() else line for line in text.strip("\n").splitlines()]
        return "\n".join([f"{name}:", *lines, ""]) if lines else ""

    text = section("data", data) + section("transforms", transforms)
    return project_load({"datenstrecke.yaml": MANIFEST, "flows/main.yaml": text, **(files or {})})
