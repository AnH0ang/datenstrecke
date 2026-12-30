"""The one canonical style of YAML files, so that hand edits and canvas edits give the same diffs."""

import re

from ruamel.yaml.comments import CommentedMap

from datenstrecke.core.documents import document_dump, document_load


def document_format(text: str) -> str:
    """Fixed indentation, common fields first, one blank line between the entries of a section."""
    document = document_load(text)
    for section in ("datasets", "transforms"):
        entries = document.get(section)
        for node in entries.values() if isinstance(entries, CommentedMap) else []:
            if isinstance(node, CommentedMap):
                fields_order(node)
    return blank_lines(comments_align(document_dump(document)))


def fields_order(node: CommentedMap) -> None:
    """Move the common fields to the top. Each one takes its comment along."""
    common = ("type", "description", "owner", "tags", "trust", "instead", "shared", "max_age")
    common += ("group", "inputs", "outputs")
    first = [key for key in common if key in node]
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
                in_section = apart = line.startswith(("datasets:", "transforms:", "notes:", "items:"))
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
