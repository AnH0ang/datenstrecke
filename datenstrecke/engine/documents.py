"""YAML 1.2 in and out. Comments, key order and untouched lines survive a round trip."""

import io
import re
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import MarkedYAMLError
from ruamel.yaml.events import AliasEvent, DocumentStartEvent, NodeEvent, ScalarEvent

WIDTH = 100
BLOCK = re.compile(r"(^|[:\-]\s+)[|>][+-]?\d?\s*(#.*)?$")
FIRST = ["type", "description", "group", "inputs", "outputs"]
SECTIONS = ("data", "transforms")


class DocumentError(Exception):
    def __init__(self, message: str, line: int) -> None:
        super().__init__(message)
        self.message = message
        self.line = line


def yaml_new() -> YAML:
    yaml = YAML()
    yaml.version = None
    yaml.width = WIDTH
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
            if isinstance(event, DocumentStartEvent):
                documents += 1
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


def plain(value: Any) -> Any:
    """The document as ordinary Python values."""
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [plain(item) for item in value]
    if isinstance(value, str):
        return str(value)
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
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


def document_format(text: str) -> str:
    """The canonical style: fixed indentation, common fields first, one blank line between data nodes and transforms."""
    document = document_load(text)
    for section in SECTIONS:
        entries = document.get(section)
        for node in entries.values() if isinstance(entries, CommentedMap) else []:
            if isinstance(node, CommentedMap):
                for index, key in enumerate(key for key in FIRST if key in node):
                    if list(node)[index] != key:
                        node.move_to_end(key, last=False) if index == 0 else reorder(node, key, index)
    stream = io.StringIO()
    yaml_new().dump(document, stream)
    return spaced(stream.getvalue())


def reorder(node: CommentedMap, key: str, index: int) -> None:
    value, comment = node[key], node.ca.items.get(key)
    del node[key]
    node.insert(index, key, value)
    if comment is not None:
        node.ca.items[key] = comment


def comments_align(text: str) -> str:
    """Comment lines take the indentation of the line they stand above."""
    lines = text.splitlines()
    indent = None
    in_text = block_scalars(lines)
    for index in range(len(lines) - 1, -1, -1):
        stripped = lines[index].lstrip()
        if not stripped or index in in_text:
            continue
        if stripped.startswith("#"):
            lines[index] = " " * (indent if indent is not None else 0) + stripped
        else:
            indent = len(lines[index]) - len(stripped)
    return "\n".join(lines) + "\n"


def block_scalars(lines: list[str]) -> set[int]:
    """Line numbers inside `|` and `>` texts, where # is not a comment."""
    found: set[int] = set()
    outer: int | None = None
    for index, line in enumerate(lines):
        indent = len(line) - len(line.lstrip())
        if outer is not None and (not line.strip() or indent > outer):
            found.add(index)
            continue
        outer = indent if BLOCK.search(line) else None
    return found


def spaced(text: str) -> str:
    """One blank line before a section and between its entries, none at the end."""
    text = comments_align(text)
    lines: list[str] = []
    in_section, in_block = False, False
    source = text.splitlines()
    in_text = block_scalars(source)

    def blank_before() -> None:
        """A blank line above what comes next, and above the comments that belong to it."""
        at = len(lines)
        while at and lines[at - 1].lstrip().startswith("#"):
            at -= 1
        if at and lines[at - 1].strip():
            lines.insert(at, "")

    for index, line in enumerate(source):
        if index in in_text:
            lines.append(line)
            continue
        if not line.strip():
            if lines and lines[-1].strip():
                lines.append("")
            continue
        indent = len(line) - len(line.lstrip())
        if indent == 0 and not line.startswith("#"):
            in_section, in_block = line.startswith(tuple(f"{section}:" for section in SECTIONS)), False
            if in_section:
                blank_before()
        if in_section and indent == 2 and not line.lstrip().startswith("#"):
            if in_block:
                blank_before()
            in_block = True
        lines.append(line.rstrip())
    return "\n".join(lines).strip("\n") + "\n"
