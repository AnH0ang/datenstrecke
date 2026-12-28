"""The first rows of a dataset, of what a transform would write, or of what breaks a check."""

from dataclasses import replace

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.payload import PreviewRequest
from datenstrecke.engine.plan import plan_create
from datenstrecke.engine.transforms import BaseLazyTransform
from datenstrecke.engine.transforms.query import Query
from datenstrecke.engine.verify import subject_of
from datenstrecke.engine.workspace import Workspace


class PreviewAnswer(BaseModel):
    """What is known about the rows of a preview."""

    rows: int = 0
    limit: int
    sampled: bool = False
    """Whether they were computed from the first rows of the inputs."""
    total: int | None = None
    outputs: list[str] = []
    output: str = ""


def preview_read(workspace: Workspace, request: PreviewRequest) -> tuple[pl.DataFrame, PreviewAnswer]:
    plan, answer = preview_plan(workspace, request)
    if request.column:
        value = pl.col(request.column).alias("value")
        plan = plan.group_by(value).len("count").sort("count", "value", descending=[True, False])
    last = request.sample.kind == "last" and not request.column
    found = (plan.tail(request.rows) if last else plan.head(request.rows)).collect()
    return found, answer.model_copy(update={"rows": found.height})


def preview_plan(workspace: Workspace, request: PreviewRequest) -> tuple[pl.LazyFrame, PreviewAnswer]:
    """The rows that were asked for, before they are read."""
    begun = workspace.project.begun.get(request.node)
    if isinstance(begun, Query) and request.ops is not None and request.ops <= len(begun.ops):
        workspace = replace(workspace, project=workspace.project.resumed(request.node))
    project = workspace.project
    if request.node not in project.needs:
        own = [item.message for item in project.diagnostics if item.node == request.node]
        raise DefinitionError(own[0] if own else f"No dataset or transform {request.node}")
    planned = plan_create(workspace, [request.node]).fingerprints()
    # The first rows are cut where they are read. Any other sample is taken from all of them.
    limit = request.limit if request.sample.kind == "first" else None
    workspace = workspace.under(planned, limit, preview=True)
    if request.violations is not None:
        return violations_preview(workspace, request, request.violations)
    if request.node in project.transforms:
        return transform_preview(workspace, request)
    return dataset_preview(workspace, request)


def transform_preview(workspace: Workspace, request: PreviewRequest) -> tuple[pl.LazyFrame, PreviewAnswer]:
    """What a transform would write to one of its outputs."""
    transform = workspace.project.transforms[request.node]
    if not isinstance(transform, BaseLazyTransform):
        raise StepError(f"A {transform.type} transform shows no rows. Open what it writes")
    if isinstance(transform, Query):
        transform = transform.model_copy(update={"ops": transform.ops[: request.ops]})
    inputs, context = workspace.inputs(request.node)
    frames = transform.compile(request.sample.take(inputs, request.limit, context), context)
    port = request.output if request.output in frames else next(iter(frames))
    return frames[port], PreviewAnswer(limit=request.limit, sampled=True, outputs=list(frames), output=port)


def dataset_preview(workspace: Workspace, request: PreviewRequest) -> tuple[pl.LazyFrame, PreviewAnswer]:
    """The rows of a snapshot, or what the dataset would hold as long as there is none."""
    name, project = request.node, workspace.project
    if project.kinds[name] == "model":
        raise StepError(f"{name} is a model and has no rows to show")
    manifest = workspace.snapshot_shown(name)
    total = manifest.rows if manifest else None
    frame = request.sample.take({name: workspace.frame(name)}, request.limit, workspace.context)[name]
    return frame, PreviewAnswer(limit=request.limit, sampled=manifest is None, total=total)


def violations_preview(workspace: Workspace, request: PreviewRequest, index: int) -> tuple[pl.LazyFrame, PreviewAnswer]:
    """The rows of the newest snapshot that break a check, also when its pointer never moved."""
    manifest = workspace.snapshot_planned(request.node)
    if manifest is None or manifest.output is None:
        raise StepError(f"{request.node} has no snapshot with this definition")
    check = workspace.project.datasets[request.node].checks[index]
    rows = check.violations(subject_of(workspace, manifest, [check]))
    if rows is None:
        raise StepError(f"A {check.tag()} check looks at the whole snapshot, not at single rows")
    return rows, PreviewAnswer(limit=request.rows)
