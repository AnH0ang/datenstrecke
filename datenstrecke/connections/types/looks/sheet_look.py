from datenstrecke.connections.types.excel_format import column_letters
from datenstrecke.connections.types.looks.look import WIDTH, FileLook, Line, filled, header_find, lines_shown
from datenstrecke.core.exceptions import DefinitionError

ROWS = 50


def sheet_look(content: bytes, *, sheet: str | None = None) -> FileLook:
    """The sheets of a workbook, and where the table of one of them starts. Without a name, that is the first."""
    # Only projects that read Excel have it.
    import fastexcel

    book = fastexcel.read_excel(content)
    if sheet and sheet not in book.sheet_names:
        raise DefinitionError(f"No sheet {sheet}. There are {', '.join(book.sheet_names)}", field="options")
    name = sheet or book.sheet_names[0]
    # Without `skip_rows`, it would leave out empty rows at the top, and the numbers would be wrong.
    found = book.load_sheet(name, header_row=None, skip_rows=0, n_rows=ROWS, dtypes="string")
    options = {"sheet_name": name} if sheet and sheet != book.sheet_names[0] else {}
    rows = [["" if cell is None else str(cell) for cell in row] for row in found.to_polars().iter_rows()]
    lines = [Line(number=number, cells=cells) for number, cells in enumerate(rows, start=1)]
    header = header_find(lines)
    if header is None:
        return FileLook(options=options, sheet=name, sheets=book.sheet_names)
    letters = [column_letters(column.absolute_index) for column in found.selected_columns]
    if header.number > next(line.number for line in lines if filled(line)):
        first = next(index for index, cell in enumerate(header.cells) if cell.strip())
        options["range"] = f"{letters[first]}{header.number}"
    return FileLook(
        options=options,
        lines=lines_shown(lines),
        header=header.number,
        letters=letters[:WIDTH],
        sheet=name,
        sheets=book.sheet_names,
    )
