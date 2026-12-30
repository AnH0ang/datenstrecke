from django.template.loader import render_to_string

from datenstrecke.registry.documents.content import Document, Table
from datenstrecke.registry.documents.markdown import written
from datenstrecke.registry.documents.plots import HEIGHT, WIDTH, curves_draw


def page_write(document: Document) -> str:
    """One HTML file that needs nothing else: no script, no font and no picture."""
    sections = [
        {
            "title": section.title,
            "text": section.text,
            "points": section.points,
            "head": columns(section.table) if section.table else [],
            "rows": [[(written(cell), isinstance(cell, int | float)) for cell in row] for row in section.table.rows]
            if section.table
            else [],
            "bars": bars(section.bars),
        }
        for section in document.sections
        if not section.empty
    ]
    figures = [(name, written(float(value))) for name, value in document.figures]
    drawings = curves_draw(document.curves)
    size = {"width": WIDTH, "height": HEIGHT}
    context = {"document": document, "figures": figures, "sections": sections, "drawings": drawings, "size": size}
    return render_to_string("registry/card.html", context)


def columns(table: Table) -> list[tuple[str, bool]]:
    """The names of the columns, and whether each holds numbers. One that is missing is an empty text."""
    cells = [[row[place] for row in table.rows if row[place] != ""] for place in range(len(table.head))]
    numeric = [bool(own) and all(isinstance(cell, int | float) for cell in own) for own in cells]
    return [*zip(table.head, numeric, strict=True)]


def bars(items: list[tuple[str, float]]) -> list[tuple[str, str, float]]:
    """The names with their numbers and how long their bars are, in percent."""
    most = max((value for _, value in items), default=0) or 1
    return [(name, written(value), round(max(value, 0) / most * 100, 1)) for name, value in items]
