import re

import polars as pl

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.sql import sql_run
from datenstrecke.engine.workspace import Workspace

SELECT = re.compile(r"(?:\s*--[^\n]*\n)*[\s(]*(?:SELECT|WITH|FROM)\b", re.IGNORECASE)


def statement_run(workspace: Workspace, query: str) -> pl.LazyFrame:
    """One SELECT over the datasets that it names, and over nothing else."""
    text = workspace.context.render(query.replace("\r\n", "\n").replace("\r", "\n"))
    if not SELECT.match(text):
        raise DefinitionError("Only a query that starts with SELECT or WITH can run here")
    return sql_run(text, {name: workspace.frame(name) for name in tables_named(workspace, text)})


def tables_named(workspace: Workspace, query: str) -> list[str]:
    """The datasets whose name stands in a query."""
    words = set(re.findall(r"\w+", query))
    return [name for name, kind in workspace.project.kinds.items() if kind == "table" and name in words]
