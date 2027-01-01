"""A project folder for tests that need no server, and short ways to write a flow or to train a model in it."""

from datetime import date
from pathlib import Path

import polars as pl

from datenstrecke.flows.check import Checked, project_check
from datenstrecke.flows.loading import project_load
from datenstrecke.flows.project import Project
from datenstrecke.projects.local import LocalProject
from datenstrecke.runs.executor import plan_run
from datenstrecke.runs.plan import Plan, plan_create
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.manifest import Manifest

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
