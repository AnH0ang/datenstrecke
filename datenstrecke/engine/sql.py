"""Runs Polars SQL. It is the only place that does, because Polars SQL can also read and write files.

Who may edit a flow may not see the disk of a worker or its network, so a query reads the tables that it is given.
"""

import re

import polars as pl

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Frames

TEXT = re.compile(r"'[^']*\.\w+[^']*'")
"""A text with an ending, which may be the path of a file."""
FILES = re.compile(rf"\bread_\w+|{TEXT.pattern}", re.IGNORECASE)
"""What a query that reads files has in it: a function such as `read_csv`, or such a text."""
NESTED = re.compile(r"\bSELECT\b|\(\s*FROM\b", re.IGNORECASE)
TABLES = re.compile(r"\b(?:FROM|JOIN)\b", re.IGNORECASE)
SINK = re.compile(r"^\s*SINK \(", re.MULTILINE)
REFUSED = "A query reads datasets by their names, and no files"


def sql_run(query: str, tables: Frames) -> pl.LazyFrame:
    """One statement over some tables, and over nothing else."""
    files_refuse(query, tables)
    return pl.SQLContext(tables).execute(query, eager=False)


def self_run(frame: pl.LazyFrame, query: str) -> pl.LazyFrame:
    """A query over one frame, which is `self` in it. The query is ours, and the expressions in it are the user's."""
    # Without a second FROM or a JOIN there is no place for a file, and looking for one takes time.
    if len(TABLES.findall(query)) > 1:
        files_refuse(query, {"self": frame})
    return frame.sql(query)


def expression_check(expression: str) -> str:
    """An expression for `pl.sql_expr`, which would open a file while it reads the expression."""
    if NESTED.search(expression) and FILES.search(expression):
        raise DefinitionError(REFUSED)
    return expression


def files_refuse(query: str, tables: Frames) -> None:
    """Polars reads any file that a query names by its path or in a function such as `read_csv`, and COPY writes one.

    Over tables that are held in memory, a plan scans something only if the query reads a file.
    """
    empty = {name: pl.DataFrame(schema=frame.collect_schema()).lazy() for name, frame in tables.items()}
    try:
        plan = plan_show(query, empty)
    except (OSError, pl.exceptions.PolarsError) as error:
        # The message of Polars would tell whether a file exists, and what is wrong with it.
        named = FILES.search(query) and str(error).split("\n")[0] != problem_without_files(query, empty)
        if named or isinstance(error, OSError):
            raise DefinitionError(REFUSED) from error
        raise
    if " SCAN [" in plan or SINK.search(plan):
        raise DefinitionError(REFUSED)


def plan_show(query: str, tables: Frames) -> str:
    return pl.SQLContext(tables).execute(query, eager=False).explain(optimized=False)


def problem_without_files(query: str, tables: Frames) -> str:
    """What is wrong with a query when no text in it can be a path. It is the same if no file is to blame."""
    if re.search(r"\bread_\w+", query, re.IGNORECASE):
        return ""
    try:
        plan_show(TEXT.sub("'x'", query), tables)
    except (OSError, pl.exceptions.PolarsError) as error:
        return str(error).split("\n")[0]
    return ""
