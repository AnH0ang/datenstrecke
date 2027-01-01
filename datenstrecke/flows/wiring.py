"""What only shows once all files are read: wiring, kinds, cycles and what triggers name."""

from collections.abc import Iterator
from graphlib import CycleError

from datenstrecke.catalog.labels import catalog_diagnostics
from datenstrecke.checks.metric import Metric
from datenstrecke.core.diagnostic import Diagnostic
from datenstrecke.core.documents import place
from datenstrecke.core.kinds import Kind
from datenstrecke.core.messages import suggest
from datenstrecke.flows.dataset import Dataset
from datenstrecke.flows.project import Project
from datenstrecke.runs.trigger_wiring import triggers_check


def graph_diagnostics(project: Project) -> Iterator[Diagnostic]:
    """Wiring, kinds, cycles and what triggers name."""
    for name in project.transforms:
        yield from outputs_check(project, name)
        yield from inputs_check(project, name)
    for name in project.datasets:
        yield from dataset_check(project, name)
    yield from catalog_diagnostics(project)
    try:
        _ = project.order
    except CycleError as error:
        cycle = error.args[1][::-1]
        yield project.diagnostic(cycle[0], f"These nodes read each other: {' → '.join(cycle)}", code="cycle")
    for file, notes in project.notes.items():
        for key, note in notes.items():
            if note.near and note.near not in project.needs and note.near not in project.entries:
                line, shown = place(project.documents[file], ("notes", key, "near"))
                message = f"The note stands beside {note.near}, which does not exist{suggest(note.near, project.needs)}"
                yield Diagnostic(severity="warning", message=message, file=file, field=shown, line=line)
    yield from triggers_check(project)


def outputs_check(project: Project, name: str) -> Iterator[Diagnostic]:
    transform, signature = project.transforms[name], project.signatures[name]
    gives = signature.outputs
    for field_name, message in transform.problems():
        yield project.diagnostic(name, message, field_name)
    for port, dataset in transform.outputs.items():
        at = f"outputs.{port}"
        if dataset in project.transforms:
            yield project.diagnostic(name, f"{dataset} is the name of a transform", at, code="duplicate")
        elif project.origins[dataset] != (name, port):
            message = f"{dataset} is already written by {project.origins[dataset][0]}"
            yield project.diagnostic(name, message, at, code="duplicate")
        if gives is not None and port not in gives:
            known = ", ".join(dict.fromkeys([*gives, *signature.spare])) or "none"
            message = f"A {transform.type} transform has no output {port}. It gives: {known}"
            yield project.diagnostic(name, message, at)
    for port in gives or {}:
        if port not in transform.outputs:
            yield project.diagnostic(name, f"The output {port} has no dataset", "outputs")


def inputs_check(project: Project, name: str) -> Iterator[Diagnostic]:
    transform, signature = project.transforms[name], project.signatures[name]
    for port, dataset in transform.inputs.items():
        at, wanted = f"inputs.{port}", signature.inputs.get(port) or signature.more
        if wanted is None:
            takes = ", ".join(signature.inputs) or "none"
            yield project.diagnostic(name, f"A {transform.type} transform has no input {port}. It takes: {takes}", at)
        if dataset not in project.datasets:
            # An entry that is there but broken has an error of its own.
            if dataset not in project.entries or project.entries[dataset].section == "transforms":
                message = f"No dataset {dataset}{suggest(dataset, project.datasets)}"
                yield project.diagnostic(name, message, at, code="unknown_node")
            continue
        kind, mode = project.kinds[dataset], project.datasets[dataset].mode
        if wanted and wanted.kind and kind != wanted.kind:
            message = f"{dataset} is {article(kind)}, but the input {port} takes {article(wanted.kind)}"
            yield project.diagnostic(name, message, at, code="wrong_kind")
        if mode != "replace":
            message = f"{dataset} is written with mode {mode}, so a snapshot holds one build and cannot be read"
            yield project.diagnostic(name, message, at)
    for port, wanted in signature.inputs.items():
        if wanted.required and port not in transform.inputs:
            yield project.diagnostic(name, f"The input {port} is missing", "inputs")
    for field_name, port in transform.mentions():
        if port not in transform.inputs:
            message = f"No input {port}. Name it in inputs to read it here{suggest(port, transform.inputs)}"
            yield project.diagnostic(name, message, field_name)


def article(kind: Kind) -> str:
    return f"{'an' if kind == 'evaluation' else 'a'} {kind}"


def dataset_check(project: Project, name: str) -> Iterator[Diagnostic]:
    spec = project.datasets[name]
    if name in project.origins:
        yield from written_check(project, name, writer=project.origins[name][0])
    elif not spec.external and spec.values is None:
        message = f"Nothing writes {name}. Name it in the outputs of a transform, or give it a connection or values"
        yield project.diagnostic(name, message, code="no_origin")
    for field_name, message in spec.values.problems() if spec.values else []:
        yield project.diagnostic(name, message, f"values.{field_name}")
    if spec.dataset and project.manifest and spec.dataset.split("/")[0] == project.manifest.project:
        message = f"{spec.dataset} is part of this project. Read {spec.dataset.split('/')[1]} by its name"
        yield project.diagnostic(name, message, "dataset")
    if spec.shared:
        yield from shared_check(project, name)
    if not project.stored(name):
        yield from unstored_check(project, name)
    yield from checks_check(project, name)


def written_check(project: Project, name: str, writer: str) -> Iterator[Diagnostic]:
    """What does not go with a transform that writes the dataset."""
    spec, kind = project.datasets[name], project.kinds[name]
    if spec.values:
        yield project.diagnostic(name, f"{writer} writes {name}, so it cannot have values of its own", "values")
    if spec.dataset is not None:
        message = f"A dataset of another project can only be read, but {writer} writes {name}"
        yield project.diagnostic(name, message, "dataset")
    if spec.request is not None:
        message = f"A request reads from a web service, but {writer} writes {name}. Give a table or a path"
        yield project.diagnostic(name, message, "request")
    if spec.query is not None:
        message = f"A query reads from a database, but {writer} writes {name}. Give a table or a path"
        yield project.diagnostic(name, message, "query")
    if spec.incremental:
        message = f"incremental reads files, but {writer} writes {name}. Remove it"
        yield project.diagnostic(name, message, "incremental")
    if spec.stored is False and project.stored(name):
        what = "An external dataset" if spec.external else article(kind).capitalize()
        yield project.diagnostic(name, f"{what} always keeps a snapshot. Remove `stored: false`", "stored")


def storing_advice(spec: Dataset) -> str:
    """How a dataset gets a snapshot. A file that is read keeps none unless it is asked to, and anything else keeps one
    unless told not to."""
    return "Remove `stored: false`" if spec.stored is False else "Set `stored: true`"


def unstored_check(project: Project, name: str) -> Iterator[Diagnostic]:
    """What does not go with a dataset that keeps no snapshot."""
    spec = project.datasets[name]
    fix = storing_advice(spec)
    if spec.checks:
        message = f"Checks need a snapshot. {fix}, or check a dataset that reads this one"
        yield project.diagnostic(name, message, "checks")
    if spec.max_age and not spec.dataset:
        message = f"Only a snapshot has an age. {fix}, or give max_age to a dataset that reads this one"
        yield project.diagnostic(name, message, "max_age")


def checks_check(project: Project, name: str) -> Iterator[Diagnostic]:
    """Whether the checks fit what the dataset holds, and whether there is something to compare it with."""
    writer = project.origins[name][0] if name in project.origins else None
    known = writer is None or project.signatures[writer].outputs is not None
    for index, check in enumerate(project.datasets[name].checks):
        if isinstance(check, Metric) and known and project.kinds[name] == "table":
            message = "A metric check belongs to a model or an evaluation"
            yield project.diagnostic(name, message, f"checks.{index}")
        against, at = check.reference(), f"checks.{index}.{check.tag()}.{'dataset' if check.waits else 'against'}"
        if against and against != "previous" and against not in project.datasets:
            yield project.diagnostic(name, f"No dataset {against}{suggest(against, project.datasets)}", at)
        elif against and check.waits:
            yield from awaited_check(project, name, against, at)
        elif against and against != "previous":
            yield from reference_check(project, name, against, at)


def shared_check(project: Project, name: str) -> Iterator[Diagnostic]:
    """Whether there is something that another project can read."""
    spec, kind = project.datasets[name], project.kinds[name]
    if kind != "table":
        yield project.diagnostic(name, f"Only a table can be shared, and {name} is {article(kind)}", "shared")
    elif not project.stored(name):
        message = f"Other projects read a snapshot. {storing_advice(spec)} to share {name}"
        yield project.diagnostic(name, message, "shared")
    elif spec.mode != "replace":
        message = f"{name} is written with mode {spec.mode}, so a snapshot holds one build and cannot be shared"
        yield project.diagnostic(name, message, "shared")


def awaited_check(project: Project, name: str, against: str, at: str) -> Iterator[Diagnostic]:
    """Whether a build can bring another dataset up to date before a check compares with it."""
    if against == name:
        yield project.diagnostic(name, "The check compares with another dataset, not with its own", at)
    elif project.kinds[against] != "table":
        yield project.diagnostic(name, f"{against} is {article(project.kinds[against])}, not a table", at)
    elif against in project.descendants(name):
        message = f"{against} comes from {name}, so it is built after the check"
        yield project.diagnostic(name, message, at)
    elif not project.stored(against):
        message = f"{against} keeps no snapshot to compare with. Set `stored: true` on it"
        yield project.diagnostic(name, message, at)


def reference_check(project: Project, name: str, against: str, at: str) -> Iterator[Diagnostic]:
    """Whether there will ever be rows to compare with. It is a warning, because such a check stops no build."""
    writer = project.origins[against][0] if project.kinds[against] == "model" else ""
    rows = project.learned(writer) if writer else against
    if rows in project.datasets and not project.stored(rows):
        message = f"{rows} keeps no snapshot to compare with. Set `stored: true` on it"
        reason = f"{against} learns from {rows}. " if writer else ""
        yield project.diagnostic(name, f"{reason}{message}", at, severity="warning", code="no_reference")
