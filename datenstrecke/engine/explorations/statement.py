import re

import polars as pl

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Frames
from datenstrecke.engine.workspace import Workspace

FILES = re.compile(r"\bread_\w+|'[^']*\.\w+[^']*'", re.IGNORECASE)
"""What a query that reads files has in it: a function such as `read_csv`, or a text with an ending."""
SELECT = re.compile(r"(?:\s*--[^\n]*\n)*[\s(]*(?:SELECT|WITH|FROM)\b", re.IGNORECASE)


def statement_run(workspace: Workspace, query: str) -> pl.LazyFrame:
    """One SELECT over the datasets that it names, and over nothing else."""
    text = workspace.context.render(query.replace("\r\n", "\n").replace("\r", "\n"))
    # Polars also knows COPY, which writes files.
    if not SELECT.match(text):
        raise DefinitionError("Only a query that starts with SELECT or WITH can run here")
    tables = {name: workspace.frame(name) for name in tables_named(workspace, text)}
    files_refuse(text, tables)
    return pl.SQLContext(tables).execute(text, eager=False)


def tables_named(workspace: Workspace, query: str) -> list[str]:
    """The datasets whose name stands in a query."""
    words = set(re.findall(r"\w+", query))
    return [name for name, kind in workspace.project.kinds.items() if kind == "table" and name in words]


def files_refuse(text: str, tables: Frames) -> None:
    """Polars reads any file that a query names by its path or in a function such as `read_csv`.

    Over tables that are held in memory, a plan scans something only if the query reads a file.
    """
    empty = {name: pl.DataFrame(schema=frame.collect_schema()).lazy() for name, frame in tables.items()}
    refused = DefinitionError("A query reads datasets by their names, and no files")
    try:
        plan = pl.SQLContext(empty).execute(text, eager=False).explain(optimized=False)
    except (OSError, pl.exceptions.PolarsError) as error:
        # The message of Polars would tell whether a file exists, and what is wrong with it.
        if FILES.search(text):
            raise refused from error
        raise
    if " SCAN [" in plan:
        raise refused
