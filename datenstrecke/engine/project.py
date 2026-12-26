"""Files to graph. A project is a mapping of paths to texts, read from a folder or from git."""

import difflib
import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, TypeAdapter, ValidationError
from ruamel.yaml.comments import CommentedMap

from datenstrecke.engine.checks.metric import Metric
from datenstrecke.engine.data import Data, Kind, Name
from datenstrecke.engine.documents import DocumentError, document_load, place, plain
from datenstrecke.engine.family import member_adapter
from datenstrecke.engine.flow import VERSION, Manifest
from datenstrecke.engine.steps import StepDescription, steps_describe
from datenstrecke.engine.transforms import Signature, Transform

MANIFEST = "datenstrecke.yaml"
SKIPPED = {".git", ".venv", ".datenstrecke", "node_modules", "__pycache__"}
TEXT = {".yaml", ".yml", ".py", ".toml", ".lock", ".md", ".txt", ".sql", ".json", ".csv", ".gitignore"}
SECTIONS = ("data", "transforms")
INPUT = "input"
"""The type of a step that reads a data node from its connection."""

DATA = TypeAdapter(Data)
TRANSFORM = member_adapter(Transform)
NAME = TypeAdapter(Name)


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


@dataclass(frozen=True)
class Project:
    files: Mapping[str, str]
    manifest: Manifest | None
    data: dict[str, Data]
    """Every data node: the ones with an entry, and the ones that only the outputs of a transform name."""
    transforms: dict[str, Transform]
    locations: dict[str, str]
    """Every name with an entry, also a broken one, to its file."""
    sections: dict[str, str]
    """Every name with an entry to `data` or `transforms`."""
    documents: dict[str, Any]
    diagnostics: list[Diagnostic] = field(default_factory=list)
    root: Path | None = None

    @cached_property
    def origins(self) -> dict[str, tuple[str, str]]:
        """Data node to the transform that writes it, and through which port. The first writer counts."""
        found: dict[str, tuple[str, str]] = {}
        for name, transform in self.transforms.items():
            for port, data in transform.outputs.items():
                found.setdefault(data, (name, port))
        return found

    @cached_property
    def functions(self) -> dict[str, StepDescription]:
        """The Python functions of the project, read from their source text."""
        return {step.function: step for step in steps_describe(self.files)}

    @cached_property
    def signatures(self) -> dict[str, Signature]:
        return {name: transform.signature(self.functions) for name, transform in self.transforms.items()}

    @cached_property
    def kinds(self) -> dict[str, Kind]:
        """What every data node holds, as far as the definitions tell."""
        found: dict[str, Kind] = dict.fromkeys(self.data, "dataset")
        for data, (name, port) in self.origins.items():
            outputs = self.signatures[name].outputs
            if outputs and port in outputs:
                found[data] = outputs[port]
        return found

    @cached_property
    def read(self) -> list[str]:
        """The data nodes that no transform writes. They are read from a connection."""
        return [name for name in self.data if name not in self.origins]

    def step_of(self, data: str) -> str:
        """The step that brings a data node up to date: the transform that writes it, or its own read."""
        return self.origins[data][0] if data in self.origins else data

    def outputs(self, step: str) -> list[str]:
        """The data nodes of a step."""
        return list(self.transforms[step].outputs.values()) if step in self.transforms else [step]

    def type_of(self, step: str) -> str:
        return self.transforms[step].type if step in self.transforms else INPUT

    def explicit(self, step: str) -> bool:
        return step in self.transforms and self.transforms[step].explicit

    def stored(self, data: str) -> bool:
        """Whether a data node keeps a snapshot."""
        spec = self.data[data]
        if data not in self.origins:
            # Files are scanned in place. A database is read once per build, so every reader sees the same rows.
            return spec.stored if spec.stored is not None else spec.path is None
        # Only rows can be read through. A model, an evaluation and what lives outside the store are kept.
        kept = self.transforms[self.origins[data][0]].always_stored or spec.external or self.kinds[data] != "dataset"
        return kept or spec.stored is not False

    @cached_property
    def edges(self) -> dict[str, list[str]]:
        """Step to the steps it reads from."""
        found: dict[str, list[str]] = {name: [] for name in self.read}
        for name, transform in self.transforms.items():
            needs = [self.step_of(data) for data in transform.inputs.values() if data in self.data]
            found[name] = list(dict.fromkeys(needs))
        return found

    @cached_property
    def order(self) -> list[str]:
        """Every step after the steps it reads from."""
        return list(TopologicalSorter(self.edges).static_order())

    @cached_property
    def reads(self) -> dict[str, list[str]]:
        """Every node to what it comes from: a transform to its inputs, a data node to its transform."""
        found: dict[str, list[str]] = {
            name: [self.origins[name][0]] if name in self.origins else [] for name in self.data
        }
        for name, transform in self.transforms.items():
            found[name] = list(dict.fromkeys(data for data in transform.inputs.values() if data in self.data))
        return found

    @cached_property
    def lock_hash(self) -> str:
        return hashlib.blake2b(self.files.get("uv.lock", "").encode(), digest_size=8).hexdigest()

    @property
    def broken(self) -> bool:
        return any(item.severity == "error" for item in self.diagnostics)

    def ancestors(self, names: Iterable[str]) -> set[str]:
        """The nodes with everything they come from, data nodes and transforms alike."""
        found: set[str] = set()
        pending = list(names)
        while pending:
            name = pending.pop()
            if name not in found and name in self.reads:
                found.add(name)
                pending += self.reads[name]
        return found

    def descendants(self, name: str) -> set[str]:
        """Everything that comes from a node."""
        found: set[str] = set()
        pending = [name]
        while pending:
            current = pending.pop()
            for other, needs in self.reads.items():
                if current in needs and other not in found:
                    found.add(other)
                    pending.append(other)
        return found

    def file_of(self, node: str) -> str:
        if node in self.locations:
            return self.locations[node]
        return self.locations.get(self.origins[node][0], "") if node in self.origins else ""

    def diagnostic(self, node: str | None, message: str, field: str = "", **values: Any) -> Diagnostic:
        """A diagnostic with its file and line. A data node without an entry points at the output that names it."""
        parts = tuple(int(part) if part.isdigit() else part for part in field.split(".") if part)
        path: tuple[Any, ...] = ()
        if node in self.sections:
            path = (self.sections[node], node, *parts)
        elif node in self.origins:
            path = ("transforms", self.origins[node][0], "outputs", self.origins[node][1])
        file = self.file_of(node) if node else ""
        line = place(self.documents.get(file), path)[0] if path else 1
        return Diagnostic(message=message, file=file, node=node, field=field, line=line, **values)


def files_read(root: Path) -> dict[str, str]:
    """Every text file of a project folder."""
    found = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.is_file() and not SKIPPED & set(relative.parts) and (path.suffix or path.name) in TEXT:
            found[relative.as_posix()] = path.read_text(encoding="utf-8", errors="replace")
    return found


def flow_files(files: Mapping[str, str]) -> list[str]:
    return sorted(path for path in files if path.startswith("flows/") and path.endswith((".yaml", ".yml")))


def message_of(error: Any) -> str:
    kind, context = error["type"], error.get("ctx", {})
    if kind == "extra_forbidden":
        return f"Unknown field {error['loc'][-1]}"
    if kind == "missing":
        return f"Missing field {error['loc'][-1]}"
    if kind == "union_tag_invalid":
        choices = [choice.strip("'") for choice in context["expected_tags"].split(", ")]
        close = difflib.get_close_matches(str(context["tag"]), choices, n=1)
        hint = f"Did you mean {close[0]}?" if close else f"Use one of: {', '.join(sorted(choices))}"
        return f"Unknown type {context['tag']}. {hint}"
    if kind == "union_tag_not_found":
        return "Say what this is: a transform needs `type`, an op or a check needs one key"
    if kind == "string_pattern_mismatch" and "[a-z][a-z0-9_]*" in context["pattern"]:
        return f"{error['input']} is not a valid name. Use lower-case letters, digits and _"
    if kind == "literal_error" and error["loc"] == ("version",):
        return (
            f"Format version {error['input']} is not supported. "
            f"Version {VERSION} has `data` and `transforms` in the place of `nodes`"
        )
    return error["msg"].removeprefix("Value error, ")


def project_load(files: Mapping[str, str], root: Path | None = None) -> Project:
    """Parse and validate every file. Problems become diagnostics, and what is valid still forms a graph."""
    found: list[Diagnostic] = []
    documents: dict[str, Any] = {}
    declared: dict[str, Data] = {}
    transforms: dict[str, Transform] = {}
    locations: dict[str, str] = {}
    sections: dict[str, str] = {}

    def add(file: str, error: Any, prefix: tuple = (), node: str | None = None) -> None:
        line, shown = place(documents[file], (*prefix, *error["loc"]))
        inner = shown.removeprefix(".".join(str(part) for part in prefix)).lstrip(".") if node else shown
        found.append(
            Diagnostic(message=message_of(error), file=file, node=node, field=inner, line=line, code=error["type"])
        )

    for file in [*([MANIFEST] if MANIFEST in files else []), *flow_files(files)]:
        try:
            documents[file] = document_load(files[file])
        except DocumentError as error:
            found.append(Diagnostic(message=error.message, file=file, line=error.line, code="syntax"))

    manifest = None
    if MANIFEST not in files:
        found.append(Diagnostic(message=f"The project has no {MANIFEST}", code="no_manifest"))
    elif MANIFEST in documents:
        try:
            manifest = Manifest.model_validate(plain(documents[MANIFEST]))
        except ValidationError as error:
            for item in error.errors():
                add(MANIFEST, item)

    for file, document in documents.items():
        if file == MANIFEST:
            continue
        for key in document:
            if key not in ("description", *SECTIONS):
                line = document.lc.key(key)[0] + 1
                message = f"Unknown field {key}"
                if key == "nodes":
                    message = f"Format version {VERSION} has `data` and `transforms` in the place of `nodes`"
                found.append(Diagnostic(message=message, file=file, field=str(key), line=line))
        for section in SECTIONS:
            entries = document.get(section) or CommentedMap()
            if not isinstance(entries, CommentedMap):
                line = document.lc.key(section)[0] + 1
                found.append(
                    Diagnostic(message=f"{section} is a mapping of names", file=file, field=section, line=line)
                )
                continue
            for name, value in entries.items():
                name = str(name)
                line = entries.lc.key(name)[0] + 1
                if name in locations:
                    message = f"The name {name} is already used in {locations[name]}"
                    found.append(Diagnostic(message=message, file=file, node=name, line=line, code="duplicate"))
                    continue
                locations[name], sections[name] = file, section
                try:
                    NAME.validate_python(name)
                    if section == "data":
                        declared[name] = DATA.validate_python(plain(value) or {})
                    else:
                        transforms[name] = TRANSFORM.validate_python(plain(value))
                except ValidationError as error:
                    for item in error.errors():
                        add(file, item, (section, name), name)

    # A data node exists as soon as an output names it. One with a broken entry keeps its place in the graph.
    data = dict(declared)
    for transform in transforms.values():
        for name in transform.outputs.values():
            if name not in transforms:
                data.setdefault(name, Data())
    project = Project(files, manifest, data, transforms, locations, sections, documents, found, root)
    return replace(project, diagnostics=[*found, *graph_diagnostics(project)])


def close_to(name: str, names: Iterable[str]) -> str:
    close = difflib.get_close_matches(name, list(names), n=1)
    return f". Did you mean {close[0]}?" if close else ""


def listed(names: Iterable[str]) -> str:
    return ", ".join(names) or "none"


def graph_diagnostics(project: Project) -> list[Diagnostic]:
    """What only shows once all files are read: wiring, kinds, cycles and trigger targets."""
    found: list[Diagnostic] = []

    def add(node: str, message: str, field_name: str = "", **values: Any) -> None:
        found.append(project.diagnostic(node, message, field_name, **values))

    unreadable = {name for name, section in project.sections.items() if section == "data" and name not in project.data}

    for name, transform in project.transforms.items():
        signature = project.signatures[name]
        for field_name, message in transform.problems():
            add(name, message, field_name)
        for port, data in transform.outputs.items():
            writer = project.origins.get(data, ("", ""))[0]
            if data in project.transforms:
                add(name, f"{data} is the name of a transform", f"outputs.{port}", code="duplicate")
            elif writer != name or list(transform.outputs.values()).count(data) > 1:
                add(name, f"{data} is already written by {writer}", f"outputs.{port}", code="duplicate")
            if signature.outputs is not None and port not in signature.outputs:
                gives = listed(signature.outputs)
                add(name, f"A {transform.type} transform has no output {port}. It gives: {gives}", f"outputs.{port}")
        for port in signature.outputs or {}:
            if port not in transform.outputs:
                add(name, f"The output {port} has no data node", "outputs")
        for port, data in transform.inputs.items():
            wanted = signature.inputs.get(port) or signature.more
            if wanted is None:
                takes = listed(signature.inputs)
                add(name, f"A {transform.type} transform has no input {port}. It takes: {takes}", f"inputs.{port}")
            if data in unreadable:
                continue
            if data not in project.data:
                hint = close_to(data, project.data)
                add(name, f"No data node {data}{hint}", f"inputs.{port}", code="unknown_node")
                continue
            kind = project.kinds[data]
            if wanted and wanted.kind and kind != wanted.kind:
                message = f"{data} is a {kind}, but the input {port} takes a {wanted.kind}"
                add(name, message, f"inputs.{port}", code="wrong_kind")
            if project.data[data].accumulates:
                mode = project.data[data].mode
                message = f"{data} is written with mode {mode}, so a snapshot holds one build and cannot be read"
                add(name, message, f"inputs.{port}")
        for port, wanted in signature.inputs.items():
            if wanted.required and port not in transform.inputs:
                add(name, f"The input {port} is missing", "inputs")
        for field_name, port in transform.mentions():
            if port not in transform.inputs:
                hint = close_to(port, transform.inputs)
                add(name, f"No input {port}. Name it in inputs to read it here{hint}", field_name)

    for name, spec in project.data.items():
        origin = project.origins.get(name)
        if origin is None and not spec.external:
            message = f"Nothing writes {name}. Name it in the outputs of a transform, or give it a connection"
            add(name, message, code="no_origin")
        if origin is not None:
            writer = project.transforms[origin[0]]
            if spec.query is not None:
                add(
                    name,
                    f"A query reads from a database, but {origin[0]} writes {name}. Give a table or a path",
                    "query",
                )
            if spec.stored is False and (writer.always_stored or project.kinds[name] != "dataset"):
                add(name, f"A {project.kinds[name]} always keeps a snapshot. Remove `stored: false`", "stored")
            elif spec.stored is False and spec.external:
                add(name, "An external data node always keeps a snapshot. Remove `stored: false`", "stored")
        if spec.checks and not project.stored(name):
            # A file that is read keeps no snapshot unless it is asked to. Anything else keeps one unless told not to.
            fix = "Remove `stored: false`" if spec.stored is False else "Set `stored: true`"
            add(name, f"Checks need a snapshot. {fix}, or check a data node that reads this one", "checks")
        measured = origin is None or project.signatures[origin[0]].outputs is not None
        for index, check in enumerate(spec.checks):
            if isinstance(check, Metric) and measured and project.kinds[name] == "dataset":
                add(name, "A metric check belongs to a model or an evaluation", f"checks.{index}")
            against = check.reference()
            if against and against != "previous" and against not in project.data:
                hint = close_to(against, project.data)
                add(name, f"No data node {against}{hint}", f"checks.{index}.{check.tag()}.against")

    try:
        _ = project.order
    except CycleError as error:
        cycle = list(reversed(error.args[1]))
        message = f"These nodes read each other: {' → '.join(cycle)}"
        found.append(project.diagnostic(cycle[0], message, code="cycle"))
    known = {*project.data, *project.transforms}
    for key, trigger in (project.manifest.triggers if project.manifest else {}).items():
        for index, target in enumerate(trigger.build):
            if target not in known:
                line, field_name = place(project.documents[MANIFEST], ("triggers", key, "build", index))
                message = f"No data node {target}{close_to(target, project.data)}"
                found.append(Diagnostic(message=message, file=MANIFEST, field=field_name, line=line))
    return found
