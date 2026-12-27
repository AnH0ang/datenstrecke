"""YAML 1.2 in and out. Comments, key order and untouched lines survive a round trip."""

import io
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import MarkedYAMLError
from ruamel.yaml.events import AliasEvent, DocumentStartEvent, NodeEvent, ScalarEvent
from ruamel.yaml.scalarstring import LiteralScalarString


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
        elif isinstance(current, LiteralScalarString) and isinstance(part, int):
            # A line of a text that starts below its key.
            line += part
            continue
        else:
            continue
        shown.append(str(part))
        current = current[part]
    return line, ".".join(shown)
