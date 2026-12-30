from typing import Any

from datenstrecke.registry.documents.content import Document, Section, Table


def markdown_write(document: Document) -> str:
    lines = [f"# {document.title}", ""]
    for section in document.sections:
        # Nothing at all when there is nothing to say.
        lines += [] if section.empty else [f"## {section.title}", "", *body(section), ""]
    return "\n".join(lines).rstrip() + "\n"


def body(section: Section) -> list[str]:
    return [
        *([section.text] if section.text else []),
        *(f"- {point}" for point in section.points),
        *(table(section.table) if section.table else []),
    ]


def table(content: Table) -> list[str]:
    def line(cells: Any) -> str:
        shown = (written(cell).replace("|", r"\|").replace("\n", " ") for cell in cells)
        return f"| {' | '.join(shown)} |"

    return [line(content.head), line(["---"] * len(content.head)), *map(line, content.rows)]


def written(value: Any) -> str:
    return f"{value:.4g}" if isinstance(value, float) else str(value)
