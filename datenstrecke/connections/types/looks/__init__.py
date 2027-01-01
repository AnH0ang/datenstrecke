"""A look at the start of a file, which says how to read it.

What it finds are the options of a dataset. The Studio writes them into the flow file, where a person can read and
correct them, so a build never guesses.
"""

from datenstrecke.connections.types.base import BaseConnection
from datenstrecke.connections.types.files import BaseFileConnection
from datenstrecke.connections.types.formats import format_of
from datenstrecke.connections.types.looks.csv_look import csv_look
from datenstrecke.connections.types.looks.look import FileLook
from datenstrecke.connections.types.looks.sheet_look import sheet_look
from datenstrecke.connections.types.place import Place
from datenstrecke.core.exceptions import DefinitionError

START = 8 * 1024**2
"""How much of a CSV file is read. The sheets of a workbook can only be told from all of it."""


def file_look(connection: BaseConnection, place: Place) -> FileLook:
    """The first file at a place. Formats that say themselves how to read them have no options to find."""
    if not isinstance(connection, BaseFileConnection):
        raise DefinitionError(f"A {connection.type} connection holds no files", field="connection")
    path = place.path or ""
    found, files = format_of(path, place.format), connection.versions(place)
    if not files:
        raise DefinitionError(f"No file at {path}", field="path", code="missing_source")
    file = next(iter(files))
    match found.name:
        case "csv":
            content = connection.start(file, START)
            return csv_look(content, whole=len(content) < START, usual=found.defaults.get("separator", ","))
        case "excel" | "ods":
            return sheet_look(connection.start(file, None), sheet=place.options.get("sheet_name"))
        case _:
            return FileLook()
