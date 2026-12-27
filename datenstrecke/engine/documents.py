"""YAML 1.2 in and out. Comments, key order and untouched lines survive a round trip."""

import io
import re
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import MarkedYAMLError
from ruamel.yaml.events import AliasEvent, DocumentStartEvent, NodeEvent, ScalarEvent


class DocumentError(Exception):
    def __init__(self, message: str, line: int) -> None:
        super().__init__(message)
        self.message = message
        self.line = line


def yaml_new() -> YAML:
    yaml = YAML()
    yaml.version = None
    yaml.width = 100
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)
    return yaml


def document_load(text: str) -> CommentedMap:
    """One YAML mapping. Anchors, aliases, merge keys and duplicate keys are errors."""
    try:
        documents = 0
        for event in YAML().parse(text):
            line = event.start_mark.line + 1
            if isinstance(event, AliasEvent):
                raise DocumentError("Aliases are not allowed. Write the value out", line)
            if isinstance(event, NodeEvent) and event.anchor:
                raise DocumentError("Anchors are not allowed. Write the value out", line)
            if isinstance(event, ScalarEvent) and event.value == "<<" and not event.style:
                raise DocumentError("Merge keys are not allowed. Write the values out", line)
            documents += isinstance(event, DocumentStartEvent)
            if documents > 1:
                raise DocumentError("A file holds one document", line)
        loaded = yaml_new().load(text)
    except MarkedYAMLError as error:
        mark = error.problem_mark or error.context_mark
        raise DocumentError(str(error.problem or error).split("\n")[0], mark.line + 1 if mark else 1) from error
    if loaded is None:
        return CommentedMap()
    if not isinstance(loaded, CommentedMap):
        raise DocumentError("The file must be a mapping", 1)
    return loaded


def document_dump(document: CommentedMap) -> str:
    stream = io.StringIO()
    yaml_new().dump(document, stream)
    return stream.getvalue()


def plain(value: Any) -> Any:
    """The document as ordinary Python values, without the marks that ruamel keeps on them."""
    match value:
        case dict():
            return {str(key): plain(item) for key, item in value.items()}
        case list():
            return [plain(item) for item in value]
        case bool():
            return value
        case str():
            return str(value)
        case int():
            return int(value)
        case float():
            return float(value)
        case _:
            return value


def place(document: Any, path: tuple[Any, ...]) -> tuple[int, str]:
    """Line and readable field path of an error location. Parts that name a union member are skipped."""
    line, current, shown = 1, document, []
    for part in path:
        if isinstance(current, CommentedMap) and part in current:
            line = current.lc.key(part)[0] + 1
        elif isinstance(current, CommentedSeq) and isinstance(part, int) and part < len(current):
            line = current.lc.item(part)[0] + 1
        else:
            continue
        shown.append(str(part))
        current = current[part]
    return line, ".".join(shown)


# ------------------------------------------------------------------ the canonical style


def document_format(text: str) -> str:
    """Fixed indentation, common fields first, one blank line between datasets and between transforms."""
    document = document_load(text)
    for section in ("datasets", "transforms"):
        entries = document.get(section)
        for node in entries.values() if isinstance(entries, CommentedMap) else []:
            if isinstance(node, CommentedMap):
                fields_order(node)
    return blank_lines(comments_align(document_dump(document)))


def fields_order(node: CommentedMap) -> None:
    """Move the common fields to the top. Each one takes its comment along."""
    first = [key for key in ("type", "description", "group", "inputs", "outputs") if key in node]
    for index, key in enumerate(first):
        if list(node)[index] == key:
            continue
        value, comment = node[key], node.ca.items.get(key)
        del node[key]
        node.insert(index, key, value)
        if comment is not None:
            node.ca.items[key] = comment


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


def block_scalars(lines: list[str]) -> set[int]:
    """Line numbers inside `|` and `>` texts, where # is not a comment."""
    found: set[int] = set()
    outer: int | None = None
    for index, line in enumerate(lines):
        if outer is not None and (not line.strip() or indent_of(line) > outer):
            found.add(index)
        else:
            outer = indent_of(line) if re.search(r"(^|[:\-]\s+)[|>][+-]?\d?\s*(#.*)?$", line) else None
    return found


def comments_align(text: str) -> list[str]:
    """Comment lines take the indentation of the line they stand above."""
    lines, indent = text.splitlines(), 0
    in_text = block_scalars(lines)
    for index in reversed(range(len(lines))):
        line = lines[index].lstrip()
        if not line or index in in_text:
            continue
        if line.startswith("#"):
            lines[index] = " " * indent + line
        else:
            indent = indent_of(lines[index])
    return lines


def blank_lines(source: list[str]) -> str:
    """One blank line before a section and between its entries, none at the end."""
    lines: list[str] = []
    in_text = block_scalars(source)
    in_section = in_entry = False
    for index, line in enumerate(source):
        if index in in_text:
            lines.append(line)
            continue
        if not line.strip():
            if lines and lines[-1].strip():
                lines.append("")
            continue
        apart = False
        if not line.lstrip().startswith("#"):
            if indent_of(line) == 0:
                in_section = apart = line.startswith(("datasets:", "transforms:"))
                in_entry = False
            elif in_section and indent_of(line) == 2:
                apart, in_entry = in_entry, True
        if apart:
            # Above the comments that belong to the line.
            at = len(lines)
            while at and lines[at - 1].lstrip().startswith("#"):
                at -= 1
            if at and lines[at - 1].strip():
                lines.insert(at, "")
        lines.append(line.rstrip())
    return "\n".join(lines).strip("\n") + "\n"
