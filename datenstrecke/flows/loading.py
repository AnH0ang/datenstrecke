"""Files to graph. A project is a mapping of paths to texts, read from a folder or from git."""

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from pydantic_core import ErrorDetails

from datenstrecke.core.diagnostic import Diagnostic
from datenstrecke.core.documents import DocumentError, document_read, place, plain
from datenstrecke.core.messages import suggest
from datenstrecke.flows.dataset import Dataset
from datenstrecke.flows.flow import MANIFEST, Flow, Manifest, flow_files
from datenstrecke.flows.plugins import broken_shown
from datenstrecke.flows.project import Entry, Project
from datenstrecke.flows.wiring import graph_diagnostics
from datenstrecke.transforms import BaseTransform


def files_read(root: Path) -> dict[str, str]:
    """Every text file of a project folder."""
    skipped = {".git", ".venv", ".datenstrecke", "node_modules", "__pycache__"}
    text = {".yaml", ".yml", ".py", ".toml", ".lock", ".md", ".txt", ".sql", ".json", ".csv", ".gitignore"}
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(root.rglob("*"))
        if path.is_file() and not skipped & set(path.relative_to(root).parts) and (path.suffix or path.name) in text
    }


def project_load(files: Mapping[str, str], root: Path | None = None) -> Project:
    """Parse and validate every file. Problems become diagnostics, and what is valid still forms a graph."""
    project = Project(files, root=root)
    if MANIFEST not in files:
        project.diagnostics.append(Diagnostic(message=f"The project has no {MANIFEST}", code="no_manifest"))
    for file in [*({MANIFEST} & files.keys()), *flow_files(files)]:
        try:
            project.documents[file] = document_read(files[file])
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
        found = [diagnostic_of(project, file, item) for item in error.errors()]
        project.diagnostics += found
        project.begun.update(queries_begin(values.get("transforms"), found))
        for item in error.errors():
            section, *rest = item["loc"]
            if rest:
                values[section].pop(rest[0], None)
            else:
                values.pop(section)
        flow = Flow.model_validate(values)
    project.datasets.update(flow.datasets)
    project.transforms.update(flow.transforms)
    project.notes[file] = flow.notes


def queries_begin(entries: Any, diagnostics: list[Diagnostic]) -> dict[str, BaseTransform]:
    """The queries that have errors only in their ops, up to the first broken one."""
    broken: dict[str, list[int | None]] = {}
    for item in diagnostics:
        place = re.match(r"ops\.(\d+)", item.field)
        broken.setdefault(item.node or "", []).append(int(place[1]) if place else None)
    found = {}
    for name, places in broken.items():
        first = min((place for place in places if place is not None), default=None)
        if first is not None and None not in places and name in (entries or {}):
            found[name] = BaseTransform.parse({**entries[name], "ops": entries[name]["ops"][:first]})
    return found


def diagnostic_of(project: Project, file: str, error: ErrorDetails) -> Diagnostic:
    """An error of a file as people should read it, with its line."""
    line, shown = place(project.documents[file], error["loc"])
    section, _, inner = shown.partition(".")
    node, _, field_name = inner.partition(".")
    if section not in ("datasets", "transforms") or not node:
        node, field_name = None, shown
    message = field_message(error)
    return Diagnostic(message=message, file=file, node=node, field=field_name, line=line, code=error["type"])


def field_message(error: ErrorDetails) -> str:
    """What is wrong with a field, in the words of somebody who writes the file."""
    context, last = error.get("ctx", {}), error["loc"][-1]
    match error["type"]:
        case "extra_forbidden" if error["loc"] in (("nodes",), ("data",)):
            return f"Format version 2 has `datasets` and `transforms` in the place of `{last}`"
        case "extra_forbidden":
            return f"Unknown field {last}"
        case "missing":
            return f"Missing field {last}"
        case "too_short" if context["min_length"] == 1:
            return f"{last} is empty. Give at least one"
        case "too_short":
            return f"{last} needs {context['min_length']}, and has {context['actual_length']}"
        case "string_too_short":
            return f"{last} is empty"
        case "union_tag_invalid":
            known = [tag.strip("'") for tag in context["expected_tags"].split(", ")]
            otherwise = broken_shown() or f". Use one of: {', '.join(sorted(known))}"
            return f"Unknown type {context['tag']}" + suggest(str(context["tag"]), known, otherwise)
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
