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

from datenstrecke.engine.documents import DocumentError, document_load, place, plain
from datenstrecke.engine.family import member_adapter
from datenstrecke.engine.flow import Manifest
from datenstrecke.engine.nodes import Node
from datenstrecke.engine.nodes.base import Name

MANIFEST = "datenstrecke.yaml"
SKIPPED = {".git", ".venv", ".datenstrecke", "node_modules", "__pycache__"}
TEXT = {".yaml", ".yml", ".py", ".toml", ".lock", ".md", ".txt", ".sql", ".json", ".csv", ".gitignore"}

NODE = member_adapter(Node)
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
    nodes: dict[str, Node]
    locations: dict[str, str]
    documents: dict[str, Any]
    diagnostics: list[Diagnostic] = field(default_factory=list)
    root: Path | None = None

    @cached_property
    def edges(self) -> dict[str, list[str]]:
        """Node to the nodes it reads."""
        return {
            name: list(dict.fromkeys(ref.split(".")[0] for ref in node.references().values()))
            for name, node in self.nodes.items()
        }

    @cached_property
    def order(self) -> list[str]:
        """Every node after its inputs."""
        known = {name: [need for need in needs if need in self.nodes] for name, needs in self.edges.items()}
        return list(TopologicalSorter(known).static_order())

    @cached_property
    def lock_hash(self) -> str:
        return hashlib.blake2b(self.files.get("uv.lock", "").encode(), digest_size=8).hexdigest()

    @property
    def broken(self) -> bool:
        return any(item.severity == "error" for item in self.diagnostics)

    def ancestors(self, names: Iterable[str]) -> set[str]:
        found: set[str] = set()
        pending = list(names)
        while pending:
            name = pending.pop()
            if name not in found and name in self.nodes:
                found.add(name)
                pending += self.edges[name]
        return found

    def descendants(self, name: str) -> set[str]:
        found: set[str] = set()
        for other in self.order:
            if any(need == name or need in found for need in self.edges[other]):
                found.add(other)
        return found

    def diagnostic(self, node: str | None, message: str, field: str = "", **values: Any) -> Diagnostic:
        """A diagnostic that knows its file and line."""
        file = self.locations.get(node or "", "")
        path = ("nodes", node, *(int(part) if part.isdigit() else part for part in field.split(".") if part))
        line = place(self.documents.get(file), path)[0] if node else 1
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
        return "Say what this is: a node needs `type`, an op or a check needs one key"
    if kind == "string_pattern_mismatch" and "[a-z][a-z0-9_]*" in context["pattern"]:
        return f"{error['input']} is not a valid name. Use lower-case letters, digits and _"
    return error["msg"].removeprefix("Value error, ")


def project_load(files: Mapping[str, str], root: Path | None = None) -> Project:
    """Parse and validate every file. Problems become diagnostics, and the valid nodes still form a graph."""
    found: list[Diagnostic] = []
    documents: dict[str, Any] = {}
    nodes: dict[str, Node] = {}
    locations: dict[str, str] = {}

    def add(file: str, error: Any, prefix: tuple = (), node: str | None = None) -> None:
        line, shown = place(documents[file], (*prefix, *error["loc"]))
        inner = shown.removeprefix(f"nodes.{node}").lstrip(".") if node else shown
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
            if key not in ("description", "nodes"):
                line = document.lc.key(key)[0] + 1
                found.append(Diagnostic(message=f"Unknown field {key}", file=file, field=str(key), line=line))
        for name, value in (document.get("nodes") or {}).items():
            name = str(name)
            line = document["nodes"].lc.key(name)[0] + 1
            if name in locations:
                message = f"The name {name} is already used in {locations[name]}"
                found.append(Diagnostic(message=message, file=file, node=name, line=line, code="duplicate"))
                continue
            locations[name] = file
            try:
                NAME.validate_python(name)
                nodes[name] = NODE.validate_python(plain(value))
            except ValidationError as error:
                for item in error.errors():
                    add(file, item, ("nodes", name), name)

    project = Project(files, manifest, nodes, locations, documents, found, root)
    return replace(project, diagnostics=[*found, *graph_diagnostics(project)])


def graph_diagnostics(project: Project) -> list[Diagnostic]:
    """What only shows once all files are read: references, kinds, cycles and trigger targets."""
    found: list[Diagnostic] = []
    names = list(project.locations)
    for name, node in project.nodes.items():
        for field_name, message in node.problems():
            found.append(project.diagnostic(name, message, field_name))
        if node.checks and not node.stored:
            message = "Checks need a stored output. Remove `materialize: false`, or move the checks to a consumer"
            found.append(project.diagnostic(name, message, "checks"))
        for local, reference in node.references().items():
            target, _, output = reference.partition(".")
            field_name = "input" if local == "self" else local if local in type(node).model_fields else "inputs"
            if target not in names:
                close = difflib.get_close_matches(target, names, n=1)
                hint = f". Did you mean {close[0]}?" if close else ""
                found.append(project.diagnostic(name, f"No node {target}{hint}", field_name, code="unknown_node"))
                continue
            if target not in project.nodes:
                continue
            upstream = project.nodes[target]
            outputs = upstream.outputs()
            if outputs is not None and output not in outputs:
                choices = ", ".join(f"{target}.{item}" for item in outputs if item) or target
                found.append(project.diagnostic(name, f"No output {reference}. Use {choices}", field_name))
            expected = node.expects(local)
            if upstream.kind == "receipt" or (
                expected and upstream.outputs() is not None and upstream.kind != expected
            ):
                message = f"{target} gives a {upstream.kind}, but a {expected or 'dataset'} is needed here"
                found.append(project.diagnostic(name, message, field_name, code="wrong_kind"))
    try:
        _ = project.order
    except CycleError as error:
        cycle = list(reversed(error.args[1]))
        message = f"These nodes read each other: {' → '.join(cycle)}"
        found.append(project.diagnostic(cycle[0], message, code="cycle"))
    for key, trigger in (project.manifest.triggers if project.manifest else {}).items():
        for index, target in enumerate(trigger.build):
            if target not in names:
                line, field_name = place(project.documents[MANIFEST], ("triggers", key, "build", index))
                message = f"No node {target}"
                found.append(Diagnostic(message=message, file=MANIFEST, field=field_name, line=line))
    return found
