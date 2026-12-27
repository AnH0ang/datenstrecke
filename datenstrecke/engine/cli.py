"""The command line. Exit code 0 is success, 1 a failed step, check or test, 2 an invalid project."""

import logging
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import typer

from datenstrecke.engine.check import project_check
from datenstrecke.engine.documents import DocumentError, document_format
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.executor import StepResult, plan_run
from datenstrecke.engine.export import transform_export
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.flowtest import flow_tests_run
from datenstrecke.engine.local import LocalProject, root_find
from datenstrecke.engine.plan import Plan, plan_create
from datenstrecke.engine.project import MANIFEST, Project, flow_files
from datenstrecke.engine.workspace import Workspace

app = typer.Typer(help="Build Polars pipelines and models from files.", no_args_is_help=True, add_completion=False)

Targets = Annotated[list[str] | None, typer.Argument(help="Data nodes, transforms or flows. None means everything.")]
Env = Annotated[str, typer.Option("--env", help="prod, or the name of a branch")]
Params = Annotated[list[str] | None, typer.Option("--param", help="name=value, may be repeated")]
Day = Annotated[str | None, typer.Option("--date", help="Logical date of the run, as 2026-12-26")]
Force = Annotated[bool, typer.Option("--force", help="Run the targets even if they are current")]
Folder = Annotated[Path, typer.Option("--project", "-C", help="The project folder")]

Url = Annotated[str, typer.Option(envvar="DATENSTRECKE_URL", help="Address of the server")]
Token = Annotated[str, typer.Option(envvar="DATENSTRECKE_TOKEN", help="A token, dst_…")]

HERE = Path()
SHOWN = {"built": "built", "reused": "reuse", "kept": "keep", "inlined": "inline", "failed": "FAIL", "skipped": "skip"}


@dataclass(frozen=True)
class Opened:
    local: LocalProject
    project: Project
    context: Context

    def plan(self, targets: list[str] | None, force: bool = False) -> Plan:
        return plan_create(
            project=self.project,
            context=self.context,
            store=self.local.store(),
            current=self.local.current(),
            targets=targets or [],
            force=force,
        )

    def workspace(self, plan: Plan, limit: int | None = None) -> Workspace:
        local = self.local
        return Workspace(
            self.project, self.context, local.store(), local.tracker(), plan.fingerprints(), local.current(), limit
        )


def params_parse(given: list[str] | None) -> dict[str, str]:
    values = {}
    for item in given or []:
        name, separator, value = item.partition("=")
        if not separator:
            raise DefinitionError(f"--param takes name=value, not {item}")
        values[name] = value
    return values


def opened(folder: Path, env: str, params: list[str] | None = None, day: str | None = None) -> Opened:
    local = LocalProject(root_find(folder), env)
    project = local.load()
    run_date = date.fromisoformat(day) if day else None
    return Opened(local, project, local.context(project, run_date, params_parse(params)))


def refused(message: str) -> typer.Exit:
    typer.echo(f"error  {message}", err=True)
    return typer.Exit(2)


def valid(folder: Path, env: str, params: list[str] | None = None, day: str | None = None) -> Opened:
    """A project whose files are right. Prints what is wrong and stops otherwise."""
    found = opened(folder, env, params, day)
    errors = [item for item in found.project.diagnostics if item.severity == "error"]
    for item in errors:
        typer.echo(item.shown(), err=True)
    if errors:
        raise typer.Exit(2)
    return found


def project_key(found: Opened) -> str:
    return found.project.manifest.project if found.project.manifest else found.local.root.name


def remote(url: str, token: str, path: str, body: dict[str, Any] | None = None) -> Any:
    import json
    import urllib.error
    import urllib.request

    request = urllib.request.Request(
        f"{url.rstrip('/')}/api/v1/{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read())["errors"][0]["detail"]
        except (ValueError, KeyError, IndexError):
            detail = str(error)
        raise refused(f"The server answered {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise refused(f"Cannot reach {url}: {error.reason}") from error


@app.command()
def init(
    name: Annotated[str, typer.Argument(help="Folder and project name")],
    template: Annotated[str, typer.Option(help="empty or churn")] = "empty",
) -> None:
    """Create a project skeleton."""
    from datenstrecke.engine.templates import template_files, template_seed

    folder = Path(name)
    if folder.exists() and any(folder.iterdir()):
        raise refused(f"{folder} is not empty")
    for path, text in template_files(template, folder.name).items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    template_seed(template, folder / "data")
    typer.echo(f"Created {folder}. Next: cd {folder} && datenstrecke build")


@app.command()
def check(env: Env = "dev", param: Params = None, day: Day = None, project: Folder = HERE) -> None:
    """Validate files, references, expressions and derived schemas, without reading data."""
    found = opened(project, env, param, day)
    checked = project_check(found.project, found.context, found.local.store(), found.local.current())
    for item in checked.diagnostics:
        typer.echo(item.shown())
    if any(item.severity == "error" for item in checked.diagnostics):
        raise typer.Exit(2)
    counts = (len(found.project.data), len(found.project.transforms), len(flow_files(found.project.files)))
    typer.echo(f"ok     {counts[0]} data nodes and {counts[1]} transforms in {counts[2]} flows")


@app.command()
def plan(
    targets: Targets = None,
    env: Env = "dev",
    param: Params = None,
    day: Day = None,
    force: Force = False,
    project: Folder = HERE,
) -> None:
    """Show what a build would do, and why."""
    for step in valid(project, env, param, day).plan(targets, force).steps:
        typer.echo(f"  {step.action:<6} {step.node:<18} {step.fingerprint}  {step.reason}")


@app.command()
def build(
    targets: Targets = None,
    env: Env = "dev",
    param: Params = None,
    day: Day = None,
    force: Force = False,
    approve: Annotated[list[str] | None, typer.Option(help="Approve a data node that waits for a person")] = None,
    on_server: Annotated[bool, typer.Option("--remote", help="Start the build on the server instead")] = False,
    url: Url = "",
    token: Token = "",
    project: Folder = HERE,
) -> None:
    """Bring data nodes up to date, in this process or on the server."""
    if on_server:
        key = project_key(opened(project, env))
        body = {"targets": targets or [], "force": force, "params": params_parse(param), "run_date": day}
        answer = remote(url, token, f"projects/{key}/build?env={env}", body)
        typer.echo(f"Run {answer['id']} is {answer['status']}")
        return
    logging.basicConfig(level=logging.WARNING, format="%(message)s", stream=sys.stderr)
    found = valid(project, env, param, day)
    ready = found.plan(targets, force)

    def report(result: StepResult) -> None:
        shown = SHOWN.get(result.status, result.status)
        rows = f"rows={result.rows:,}" if result.rows is not None else ""
        # What was built says how much. Anything else says why nothing was built.
        detail = result.error or rows or ("" if result.status == "built" else result.reason)
        typer.echo(f"  {shown:<6} {result.node:<18} {result.fingerprint:<12}  {detail}".rstrip())
        for item in result.checks:
            if item.status != "passed":
                typer.echo(f"         {item.severity:<6} {item.node}: {item.label}: {item.detail}")

    results = plan_run(
        found.workspace(ready),
        ready,
        publish=found.local.publish,
        report=report,
        approved=frozenset(approve or []),
    )
    if any(result.status in ("failed", "waiting") for result in results):
        raise typer.Exit(1)


@app.command()
def preview(
    data: str, rows: int = 10, env: Env = "dev", param: Params = None, day: Day = None, project: Folder = HERE
) -> None:
    """Print the first rows of a dataset. What it reads is cut at 100,000 rows."""
    import polars as pl

    found = valid(project, env, param, day)
    if data not in found.project.data:
        raise refused(f"No data node {data}")
    frame = found.workspace(found.plan([data]), limit=100_000).frame(data)
    with pl.Config(tbl_rows=rows, tbl_cols=-1):
        typer.echo(frame.head(rows).collect())


@app.command()
def export(transform: str, env: Env = "dev", param: Params = None, day: Day = None, project: Folder = HERE) -> None:
    """Print a query or sql transform as Polars code."""
    found = valid(project, env, param, day)
    if transform not in found.project.transforms:
        raise refused(f"No transform {transform}")
    typer.echo(transform_export(transform, found.project.transforms[transform], found.context), nl=False)


@app.command("test")
def flow_test(env: Env = "dev", param: Params = None, day: Day = None, project: Folder = HERE) -> None:
    """Run the flow tests in tests/*.yaml against their fixtures."""
    found = valid(project, env, param, day)
    results = flow_tests_run(found.project, found.context)
    for result in results:
        typer.echo(f"  {'pass' if result.passed else 'FAIL'}  {result.name}  ({result.file})")
        if not result.passed:
            typer.echo(result.message)
    typer.echo(f"{sum(result.passed for result in results)} of {len(results)} tests passed")
    if not all(result.passed for result in results):
        raise typer.Exit(1)


@app.command()
def fmt(
    only_check: Annotated[bool, typer.Option("--check", help="Change nothing, fail if a file would change")] = False,
    project: Folder = HERE,
) -> None:
    """Rewrite YAML files in the canonical style."""
    root = root_find(project)
    changed = 0
    for path in [root / MANIFEST, *sorted((root / "flows").glob("*.y*ml"))]:
        text = path.read_text()
        formatted = document_format(text)
        if formatted != text:
            changed += 1
            typer.echo(f"  {'would change' if only_check else 'formatted'} {path.relative_to(root)}")
            if not only_check:
                path.write_text(formatted)
    if only_check and changed:
        raise typer.Exit(1)


@app.command()
def migrate(project: Folder = HERE) -> None:
    """Upgrade files to the current format version."""
    found = opened(project, "dev")
    if not found.project.manifest:
        wrong = [item.message for item in found.project.diagnostics if item.file == MANIFEST]
        raise refused(wrong[0] if wrong else f"{MANIFEST} is not valid")
    typer.echo(f"Format version {found.project.manifest.version} is current. Nothing to migrate")


@app.command()
def push(
    branch: Annotated[str, typer.Argument(help="The branch on the server")],
    url: Url,
    token: Token,
    message: Annotated[str, typer.Option("--message", "-m")] = "Push from the command line",
    project: Folder = HERE,
) -> None:
    """Commit the files of this folder to a branch on the server."""
    found = opened(project, "dev")
    key = project_key(found)
    known = {item["path"]: item for item in remote(url, token, f"projects/{key}/files?ref={branch}")["files"]}
    files = [
        {"path": path, "content": text, "base_hash": known[path]["hash"] if path in known else None}
        for path, text in found.project.files.items()
    ]
    answer = remote(url, token, f"projects/{key}/commits", {"branch": branch, "message": message, "files": files})
    typer.echo(f"Committed {answer['commit'][:7]} to {branch}" if answer["changed"] else "Nothing to push")


def main() -> None:
    try:
        app()
    except (DefinitionError, StepError, DocumentError) as error:
        typer.echo(f"error  {error}", err=True)
        sys.exit(2)
    except ValueError as error:
        typer.echo(f"error  {error}", err=True)
        sys.exit(2)
