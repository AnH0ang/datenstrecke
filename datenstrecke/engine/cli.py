"""The command line. Exit code 0 is success, 1 a failed step, check or test, 2 an invalid project."""

import logging
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import typer

from datenstrecke.engine.check import project_check
from datenstrecke.engine.documents import DocumentError
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.executor import StepResult, plan_run
from datenstrecke.engine.flow import MANIFEST, flow_files
from datenstrecke.engine.flowtest import flow_tests_run
from datenstrecke.engine.formatting import document_format
from datenstrecke.engine.learning.notebook import notebook_write
from datenstrecke.engine.loading import files_read
from datenstrecke.engine.local import LocalProject, root_find
from datenstrecke.engine.plan import plan_create
from datenstrecke.engine.reports.loading import report_files
from datenstrecke.engine.workspace import Workspace

app = typer.Typer(help="Build Polars pipelines and models from files.", no_args_is_help=True, add_completion=False)

Targets = Annotated[list[str] | None, typer.Argument(help="Datasets, transforms or flows. None means everything.")]
Env = Annotated[str, typer.Option("--env", help="prod, or the name of a branch")]
Params = Annotated[list[str] | None, typer.Option("--param", help="name=value, may be repeated")]
Day = Annotated[str | None, typer.Option("--date", help="Logical date of the run, as 2026-12-26")]
Force = Annotated[bool, typer.Option("--force", help="Run the targets even if they are current")]
Folder = Annotated[Path, typer.Option("--project", "-C", help="The project folder")]

Url = Annotated[str, typer.Option(envvar="DATENSTRECKE_URL", help="Address of the server")]
Token = Annotated[str, typer.Option(envvar="DATENSTRECKE_TOKEN", help="A token, dst_…")]

HERE = Path()


def params_parse(given: list[str] | None) -> dict[str, str]:
    values = {}
    for item in given or []:
        name, separator, value = item.partition("=")
        if not separator:
            raise DefinitionError(f"--param takes name=value, not {item}")
        values[name] = value
    return values


def opened(folder: Path, env: str, params: list[str] | None = None, day: str | None = None) -> Workspace:
    run_date = date.fromisoformat(day) if day else None
    return LocalProject(root_find(folder), env).workspace(run_date, params_parse(params))


def valid(folder: Path, env: str, params: list[str] | None = None, day: str | None = None) -> Workspace:
    """A project whose files are right. Prints what is wrong and stops otherwise."""
    workspace = opened(folder, env, params, day)
    for item in workspace.project.errors:
        typer.echo(item.shown(), err=True)
    if workspace.project.errors:
        raise typer.Exit(2)
    return workspace


def refused(message: str) -> typer.Exit:
    typer.echo(f"error  {message}", err=True)
    return typer.Exit(2)


def project_key(folder: Path) -> str:
    """The name of the project on a server."""
    project = LocalProject(root_find(folder)).load()
    if not project.manifest:
        raise refused(f"{MANIFEST} is not valid")
    return project.manifest.project


def remote(url: str, token: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Ask the API of a server. A body makes it a POST."""
    import httpx

    try:
        response = httpx.request(
            "GET" if body is None else "POST",
            f"{url.rstrip('/')}/api/v1/{path}",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
        )
    except httpx.TransportError as error:
        raise refused(f"Cannot reach {url}: {error}") from error
    if response.is_error:
        known = "application/json" in response.headers.get("Content-Type", "")
        detail = response.json()["errors"][0]["detail"] if known else response.reason_phrase
        raise refused(f"The server answered {response.status_code}: {detail}")
    return response.json()


@app.command()
def init(
    name: Annotated[str, typer.Argument(help="Folder and project name")],
    template: Annotated[str, typer.Option(help="empty, churn, bakery or bikeshare")] = "empty",
) -> None:
    """Create a project skeleton."""
    from datenstrecke.engine.templates import template_get

    folder = Path(name)
    if folder.exists() and any(folder.iterdir()):
        raise refused(f"{folder} is not empty")
    chosen = template_get(template)
    for path, text in chosen.files(folder.name).items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    # The connection `project` is the folder `data` itself on a laptop.
    chosen.seed(folder / "data", folder / "data")
    # Only uv can finish the lockfile: it holds the hashes that PyPI has of the installed version.
    uv = shutil.which(os.environ.get("UV", "uv"))
    if uv is None or subprocess.run([uv, "lock", "--quiet"], cwd=folder, check=False).returncode:
        typer.echo(f"warn   {folder / 'uv.lock'} is not up to date. Run uv lock in the project", err=True)
    typer.echo(f"Created {folder}. Next: cd {folder} && uv run datenstrecke build")


@app.command()
def check(env: Env = "dev", param: Params = None, day: Day = None, project: Folder = HERE) -> None:
    """Validate files, references, expressions and derived schemas, without reading data."""
    workspace = opened(project, env, param, day)
    diagnostics = project_check(workspace).diagnostics
    for item in diagnostics:
        typer.echo(item.shown())
    if any(item.severity == "error" for item in diagnostics):
        raise typer.Exit(2)
    found = workspace.project
    flows, reports = len(flow_files(found.files)), len(report_files(found.files))
    more = f", and {reports} reports" if reports else ""
    typer.echo(f"ok     {len(found.datasets)} datasets and {len(found.transforms)} transforms in {flows} flows{more}")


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
    for step in plan_create(valid(project, env, param, day), targets or [], force=force).steps:
        typer.echo(f"  {step.action:<6} {step.node:<18} {step.fingerprint}  {step.reason}")


@app.command()
def build(
    targets: Targets = None,
    env: Env = "dev",
    param: Params = None,
    day: Day = None,
    force: Force = False,
    approve: Annotated[list[str] | None, typer.Option(help="Approve a dataset that waits for a person")] = None,
    on_server: Annotated[bool, typer.Option("--remote", help="Start the build on the server instead")] = False,
    url: Url = "",
    token: Token = "",
    project: Folder = HERE,
) -> None:
    """Bring datasets up to date, in this process or on the server."""
    if on_server:
        body = {"targets": targets or [], "force": force, "params": params_parse(param), "run_date": day}
        answer = remote(url, token, f"projects/{project_key(project)}/build?env={env}", body)
        typer.echo(f"Run {answer['id']} is {answer['status']}")
        return
    logging.basicConfig(level=logging.WARNING, format="%(message)s", stream=sys.stderr)
    workspace = valid(project, env, param, day)
    results = plan_run(
        workspace,
        plan_create(workspace, targets or [], force=force),
        publish=LocalProject(root_find(project), env).publish,
        report=result_show,
        approved=frozenset(approve or []),
    )
    if any(result.status in ("failed", "waiting") for result in results):
        raise typer.Exit(1)


def result_show(result: StepResult) -> None:
    """One line per step, and one for each check that did not pass."""
    words = {"reused": "reuse", "kept": "keep", "inlined": "inline", "failed": "FAIL", "skipped": "skip"}
    rows = f"rows={result.rows:,}" if result.rows is not None else ""
    # What was built says how much. Anything else says why nothing was built.
    detail = result.error or rows or ("" if result.status == "built" else result.reason)
    shown = words.get(result.status, result.status)
    typer.echo(f"  {shown:<6} {result.node:<18} {result.fingerprint:<12}  {detail}".rstrip())
    for item in result.checks:
        if item.status != "passed":
            typer.echo(f"         {item.severity:<6} {item.node}: {item.label}: {item.detail}")


@app.command()
def preview(
    dataset: str, rows: int = 10, env: Env = "dev", param: Params = None, day: Day = None, project: Folder = HERE
) -> None:
    """Print the first rows of a dataset. What it reads is cut at 100,000 rows."""
    import polars as pl

    workspace = valid(project, env, param, day)
    if dataset not in workspace.project.datasets:
        raise refused(f"No dataset {dataset}")
    planned = plan_create(workspace, [dataset]).fingerprints()
    frame = workspace.under(planned, limit=100_000, preview=True).frame(dataset)
    with pl.Config(tbl_rows=rows, tbl_cols=-1):
        typer.echo(frame.head(rows).collect())


@app.command()
def export(
    transform: Annotated[str, typer.Argument(help="A transform, or a model")],
    env: Env = "dev",
    param: Params = None,
    day: Day = None,
    project: Folder = HERE,
) -> None:
    """Print a query or sql transform as Polars code, or the training code of a model as a notebook."""
    workspace = valid(project, env, param, day)
    found = workspace.project
    if found.kinds.get(transform) == "model":
        manifest = workspace.snapshot(transform)
        if manifest is None or manifest.model is None:
            raise refused(f"{transform} has no version in {env}. Build it first")
        typer.echo(notebook_write(transform, manifest.model), nl=False)
        return
    if transform not in found.transforms:
        raise refused(f"No transform or model {transform}")
    typer.echo(found.transforms[transform].export(transform, workspace.context), nl=False)


@app.command("test")
def flow_test(env: Env = "dev", param: Params = None, day: Day = None, project: Folder = HERE) -> None:
    """Run the flow tests in tests/*.yaml against their fixtures."""
    results = flow_tests_run(valid(project, env, param, day))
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
    for path in [root / MANIFEST, *sorted((root / "flows").glob("*.y*ml")), *sorted((root / "reports").glob("*.y*ml"))]:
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
    found = LocalProject(root_find(project)).load()
    if not found.manifest:
        wrong = [item.message for item in found.diagnostics if item.file == MANIFEST]
        raise refused(wrong[0] if wrong else f"{MANIFEST} is not valid")
    typer.echo(f"Format version {found.manifest.version} is current. Nothing to migrate")


@app.command()
def push(
    branch: Annotated[str, typer.Argument(help="The branch on the server")],
    url: Url,
    token: Token,
    message: Annotated[str, typer.Option("--message", "-m")] = "Push from the command line",
    project: Folder = HERE,
) -> None:
    """Commit the files of this folder to a branch on the server."""
    key = project_key(project)
    hashes = {item["path"]: item["hash"] for item in remote(url, token, f"projects/{key}/files?ref={branch}")["files"]}
    files = [
        {"path": path, "content": text, "base_hash": hashes.get(path)}
        for path, text in files_read(root_find(project)).items()
    ]
    answer = remote(url, token, f"projects/{key}/commits", {"branch": branch, "message": message, "files": files})
    typer.echo(f"Committed {answer['commit'][:7]} to {branch}" if answer["changed"] else "Nothing to push")


@app.command()
def mcp(url: Url, token: Token) -> None:
    """Serve the tools with which an AI agent works on a project of the server, on stdin and stdout."""
    try:
        from datenstrecke.mcp.api import Api
        from datenstrecke.mcp.server import server_create
    except ModuleNotFoundError as error:
        raise refused(f"{error}. Install datenstrecke with the extra `mcp`") from error
    server_create(Api(url, token)).run()


def main() -> None:
    try:
        app()
    except (DefinitionError, StepError, DocumentError, ValueError) as error:
        typer.echo(f"error  {error}", err=True)
        sys.exit(2)
