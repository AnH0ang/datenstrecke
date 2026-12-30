"""The same email without HTML."""

from datenstrecke.reports.email.blocks import Block, Figures, Grid, Prose


def letter_text(
    *, blocks: list[Block], title: str, description: str, age: str, warnings: list[str], link: str, reason: str
) -> str:
    parts = [title, description, age, *warnings, link, *map(block_text, blocks), reason]
    return "\n\n".join(part for part in parts if part) + "\n"


def block_text(block: Block) -> str:
    match block:
        case Figures(items):
            return "\n".join(f"{item.title}: {item.value}" + (f" ({item.note})" if item.note else "") for item in items)
        case Prose(title, text):
            return "\n\n".join(filter(None, [title, text.strip()]))
        case Grid():
            lines = [block.title.upper(), *grid_lines(block), block.note]
            return "\n".join(line for line in lines if line)


def grid_lines(grid: Grid) -> list[str]:
    """Columns that stand below each other, with numbers on the right."""
    if not grid.lines:
        return []
    rows = [[head.text for head in grid.head], *(line.cells for line in grid.lines)]
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    return [
        "  ".join(
            cell.rjust(width) if head.number else cell.ljust(width)
            for cell, width, head in zip(row, widths, grid.head, strict=True)
        ).rstrip()
        for row in rows
    ]
