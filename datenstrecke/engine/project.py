"""Files to graph. A project is a mapping of paths to texts, read from a folder or from git."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Any, Literal, NamedTuple

from pydantic import BaseModel, ValidationError
from pydantic_core import ErrorDetails

from datenstrecke.engine.checks import Metric
from datenstrecke.engine.dataset import Dataset, Kind
from datenstrecke.engine.documents import DocumentError, document_load, place, plain
from datenstrecke.engine.errors import suggest
from datenstrecke.engine.flow import Flow, Manifest
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.steps import StepFunction, steps_describe
from datenstrecke.engine.transforms import LazyTransform, Signature, Transform

MANIFEST = "datenstrecke.yaml"


class Diagnostic(BaseModel):
    severity: Literal["error", "warning"] = "error"
    message: str
    file: str = ""
    node: str | None = None
    field: str = ""
    line: int = 1
    code: str = "invalid"

    def shown(self) -> str:
        at = f"{self.file}:{self.line}" if self.file else "project"
        node = f"{self.node}: " if self.node else ""
        return f"{self.severity:<6} {at}: {node}{self.message}"


class Entry(NamedTuple):
    """Where a node is written down."""

    file: str
    section: Literal["datasets", "transforms"]


@dataclass
class Project:
    files: Mapping[str, str]
    manifest: Manifest | None = None
    datasets: dict[str, Dataset] = field(default_factory=dict)
    """Every dataset: the ones with an entry, and the ones that only the outputs of a transform name."""
    transforms: dict[str, Transform] = field(default_factory=dict)
    entries: dict[str, Entry] = field(default_factory=dict)
    """Every name with an entry, also a broken one."""
    documents: dict[str, Any] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    root: Path | None = None

    @property
    def errors(self) -> list[Diagnostic]:
        return [item for item in self.diagnostics if item.severity == "error"]

    # -------------------------------------------------------------- what a dataset is

    @cached_property
    def origins(self) -> dict[str, tuple[str, str]]:
        """Dataset to the transform that writes it, and through which port. The first writer counts."""
        found: dict[str, tuple[str, str]] = {}
        for name, transform in self.transforms.items():
            for port, dataset in transform.outputs.items():
                found.setdefault(dataset, (name, port))
        return found

    @cached_property
    def functions(self) -> dict[str, StepFunction]:
        """The Python functions of the project, by reference."""
        return steps_describe(self.files)

    @cached_property
    def signatures(self) -> dict[str, Signature]:
        return {name: transform.signature(self.functions) for name, transform in self.transforms.items()}

    @cached_property
    def kinds(self) -> dict[str, Kind]:
        """What every dataset holds, as far as the definitions tell."""
        found: dict[str, Kind] = dict.fromkeys(self.datasets, "table")
        for dataset, (name, port) in self.origins.items():
            found[dataset] = (self.signatures[name].outputs or {}).get(port, "table")
        return found

    def stored(self, dataset: str) -> bool:
        """Whether a dataset keeps a snapshot."""
        spec = self.datasets[dataset]
        if dataset not in self.origins:
            # Files are scanned in place. A database is read once per build, so every reader sees the same rows.
            return spec.stored if spec.stored is not None else spec.path is None
        # Only a plan can be read through. What runs, a model and what lives outside the store are kept.
        plan = isinstance(self.transforms[self.origins[dataset][0]], LazyTransform) and self.kinds[dataset] == "table"
        return spec.stored is not False or spec.external or not plan

    # -------------------------------------------------------------- the graph of steps

    def step_of(self, dataset: str) -> str:
        """The step that brings a dataset up to date: the transform that writes it, or its own read."""
        return self.origins[dataset][0] if dataset in self.origins else dataset

    def outputs(self, step: str) -> list[str]:
        """The datasets of a step."""
        return list(self.transforms[step].outputs.values()) if step in self.transforms else [step]

    def type_of(self, step: str) -> str:
        """The type of a transform, or `input` for a dataset that is read from its connection."""
        return self.transforms[step].type if step in self.transforms else "input"

    def explicit(self, step: str) -> bool:
        return step in self.transforms and self.transforms[step].explicit

    @cached_property
    def edges(self) -> dict[str, list[str]]:
        """Step to the steps it reads from."""
        found: dict[str, list[str]] = {name: [] for name in self.datasets if name not in self.origins}
        for name in self.transforms:
            found[name] = list(dict.fromkeys(self.step_of(dataset) for dataset in self.needs[name]))
        return found

    @cached_property
    def order(self) -> list[str]:
        """Every step after the steps it reads from."""
        return list(TopologicalSorter(self.edges).static_order())

    # -------------------------------------------------------------- the graph of nodes

    @cached_property
    def needs(self) -> dict[str, list[str]]:
        """Every node to what it comes from: a transform to its inputs, a dataset to its transform."""
        found = {name: [self.origins[name][0]] if name in self.origins else [] for name in self.datasets}
        for name, transform in self.transforms.items():
            found[name] = [dataset for dataset in dict.fromkeys(transform.inputs.values()) if dataset in self.datasets]
        return found

    def ancestors(self, name: str) -> set[str]:
        """Everything that a node comes from, datasets and transforms alike."""
        return reached(name, self.needs)

    def descendants(self, name: str) -> set[str]:
        """Everything that comes from a node."""
        readers: dict[str, list[str]] = {}
        for node, needs in self.needs.items():
            for need in needs:
                readers.setdefault(need, []).append(node)
        return reached(name, readers)

    # -------------------------------------------------------------- where things are written

    @cached_property
    def lock_hash(self) -> str:
        return digest(self.files.get("uv.lock", ""))

    def file_of(self, node: str) -> str:
        if node in self.entries:
            return self.entries[node].file
        return self.file_of(self.origins[node][0]) if node in self.origins else ""

    def diagnostic(self, node: str, message: str, field: str = "", **values: Any) -> Diagnostic:
        """A diagnostic with its file and line. A dataset without an entry points at the output that names it."""
        if node in self.entries:
            path = (
                self.entries[node].section,
                node,
                *(int(part) if part.isdigit() else part for part in field.split(".")),
            )
        else:
            transform, port = self.origins[node]
            path = ("transforms", transform, "outputs", port)
        file = self.file_of(node)
        line = place(self.documents[file], path)[0]
        return Diagnostic(message=message, file=file, node=node, field=field, line=line, **values)


def reached(start: str, following: Mapping[str, list[str]]) -> set[str]:
    """Everything that can be reached from a node, without the node."""
    found: set[str] = set()
    pending = list(following.get(start, []))
    while pending:
        name = pending.pop()
        if name not in found:
            found.add(name)
            pending += following.get(name, [])
    return found


# ------------------------------------------------------------------ loading


def files_read(root: Path) -> dict[str, str]:
    """Every text file of a project folder."""
    skipped = {".git", ".venv", ".datenstrecke", "node_modules", "__pycache__"}
    text = {".yaml", ".yml", ".py", ".toml", ".lock", ".md", ".txt", ".sql", ".json", ".csv", ".gitignore"}
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(root.rglob("*"))
        if path.is_file() and not skipped & set(path.relative_to(root).parts) and (path.suffix or path.name) in text
    }


def flow_files(files: Iterable[str]) -> list[str]:
    return sorted(path for path in files if path.startswith("flows/") and path.endswith((".yaml", ".yml")))


def project_load(files: Mapping[str, str], root: Path | None = None) -> Project:
    """Parse and validate every file. Problems become diagnostics, and what is valid still forms a graph."""
    project = Project(files, root=root)
    if MANIFEST not in files:
        project.diagnostics.append(Diagnostic(message=f"The project has no {MANIFEST}", code="no_manifest"))
    for file in [*({MANIFEST} & files.keys()), *flow_files(files)]:
        try:
            project.documents[file] = document_load(files[file])
        except DocumentError as error:
            project.diagnostics.append(Diagnostic(message=error.message, file=file, line=error.line, code="syntax"))
            continue
        if file == MANIFEST:
            manifest_read(project)
        else:
            flow_read(project, file)
    # A dataset exists as soon as an output names it. One with a broken entry keeps its place in the graph.
    for transform in project.transforms.values():
        for name in transform.outputs.values():
            if name not in project.transforms:
                project.datasets.setdefault(name, Dataset())
    project.diagnostics += list(graph_diagnostics(project))
    return project


def manifest_read(project: Project) -> None:
    try:
        project.manifest = Manifest.model_validate(plain(project.documents[MANIFEST]))
    except ValidationError as error:
        project.diagnostics += [diagnostic_of(project, MANIFEST, item) for item in error.errors()]


def flow_read(project: Project, file: str) -> None:
    """Add the nodes of a flow file. What is broken is reported and left out, and the rest still counts."""
    values = {key: value for key, value in plain(project.documents[file]).items() if value is not None}
    for section in ("datasets", "transforms"):
        entries = values.get(section)
        if not isinstance(entries, dict):
            continue
        for name in list(entries):
            if name in project.entries:
                message = f"The name {name} is already used in {project.entries[name].file}"
                line = place(project.documents[file], (section, name))[0]
                project.diagnostics.append(
                    Diagnostic(message=message, file=file, node=name, line=line, code="duplicate")
                )
                del entries[name]
            else:
                project.entries[name] = Entry(file, section)
    try:
        flow = Flow.model_validate(values)
    except ValidationError as error:
        for item in error.errors():
            project.diagnostics.append(diagnostic_of(project, file, item))
            section, *rest = item["loc"]
            if rest:
                values[section].pop(rest[0], None)
            else:
                values.pop(section)
        flow = Flow.model_validate(values)
    project.datasets.update(flow.datasets)
    project.transforms.update(flow.transforms)


def diagnostic_of(project: Project, file: str, error: ErrorDetails) -> Diagnostic:
    """An error of a file as people should read it, with its line."""
    line, shown = place(project.documents[file], error["loc"])
    section, _, inner = shown.partition(".")
    node, _, field_name = inner.partition(".")
    if section not in ("datasets", "transforms") or not node:
        node, field_name = None, shown
    return Diagnostic(message=message_of(error), file=file, node=node, field=field_name, line=line, code=error["type"])


def message_of(error: ErrorDetails) -> str:
    context, last = error.get("ctx", {}), error["loc"][-1]
    match error["type"]:
        case "extra_forbidden" if error["loc"] in (("nodes",), ("data",)):
            return f"Format version 2 has `datasets` and `transforms` in the place of `{last}`"
        case "extra_forbidden":
            return f"Unknown field {last}"
        case "missing":
            return f"Missing field {last}"
        case "union_tag_invalid":
            known = [tag.strip("'") for tag in context["expected_tags"].split(", ")]
            return f"Unknown type {context['tag']}" + suggest(
                str(context["tag"]), known, f". Use one of: {', '.join(sorted(known))}"
            )
        case "union_tag_not_found":
            return "Say what this is: a transform needs `type`, an op or a check needs one key"
        case "string_pattern_mismatch" if "[a-z][a-z0-9_]*" in context["pattern"]:
            return f"{error['input']} is not a valid name. Use lower-case letters, digits and _"
        case "literal_error" if last == "version":
            return (
                f"Format version {error['input']} is not supported. "
                "Version 2 has `datasets` and `transforms` in the place of `nodes`"
            )
        case _:
            return error["msg"].removeprefix("Value error, ")


# ------------------------------------------------------------------ what only shows once all files are read


def graph_diagnostics(project: Project) -> Iterator[Diagnostic]:
    """Wiring, kinds, cycles and trigger targets."""
    for name in project.transforms:
        yield from outputs_check(project, name)
        yield from inputs_check(project, name)
    for name in project.datasets:
        yield from dataset_check(project, name)
    try:
        _ = project.order
    except CycleError as error:
        cycle = error.args[1][::-1]
        yield project.diagnostic(cycle[0], f"These nodes read each other: {' → '.join(cycle)}", code="cycle")
    for key, trigger in (project.manifest.triggers if project.manifest else {}).items():
        for index, target in enumerate(trigger.build):
            if target not in project.needs:
                line, shown = place(project.documents[MANIFEST], ("triggers", key, "build", index))
                message = f"No dataset {target}{suggest(target, project.datasets)}"
                yield Diagnostic(message=message, file=MANIFEST, field=shown, line=line)


def outputs_check(project: Project, name: str) -> Iterator[Diagnostic]:
    transform, gives = project.transforms[name], project.signatures[name].outputs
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
            message = f"A {transform.type} transform has no output {port}. It gives: {', '.join(gives) or 'none'}"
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
    spec, kind = project.datasets[name], project.kinds[name]
    writer = project.origins[name][0] if name in project.origins else None
    if writer is None and not spec.external:
        message = f"Nothing writes {name}. Name it in the outputs of a transform, or give it a connection"
        yield project.diagnostic(name, message, code="no_origin")
    if writer and spec.query is not None:
        message = f"A query reads from a database, but {writer} writes {name}. Give a table or a path"
        yield project.diagnostic(name, message, "query")
    if writer and spec.stored is False and project.stored(name):
        what = "An external dataset" if spec.external else article(kind).capitalize()
        yield project.diagnostic(name, f"{what} always keeps a snapshot. Remove `stored: false`", "stored")
    if spec.checks and not project.stored(name):
        # A file that is read keeps no snapshot unless it is asked to. Anything else keeps one unless told not to.
        fix = "Remove `stored: false`" if spec.stored is False else "Set `stored: true`"
        message = f"Checks need a snapshot. {fix}, or check a dataset that reads this one"
        yield project.diagnostic(name, message, "checks")
    known = writer is None or project.signatures[writer].outputs is not None
    for index, check in enumerate(spec.checks):
        if isinstance(check, Metric) and known and kind == "table":
            message = "A metric check belongs to a model or an evaluation"
            yield project.diagnostic(name, message, f"checks.{index}")
        against = check.reference()
        if against and against != "previous" and against not in project.datasets:
            message = f"No dataset {against}{suggest(against, project.datasets)}"
            yield project.diagnostic(name, message, f"checks.{index}.{check.tag()}.against")
