from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

import polars as pl
from polars.exceptions import PolarsError

from datenstrecke.engine.diagnostic import Diagnostic
from datenstrecke.engine.errors import DefinitionError, StepError, message_of
from datenstrecke.engine.reports.loading import ReportFile, reports_load
from datenstrecke.engine.workspace import Workspace


@dataclass(frozen=True)
class Outline(Workspace):
    """The project with tables that have their columns and no rows."""

    schemas: Mapping[str, pl.Schema] = field(default_factory=dict)

    def frame(self, dataset: str) -> pl.LazyFrame:
        return pl.LazyFrame(schema=self.schemas[dataset])


def reports_check(workspace: Workspace, schemas: Mapping[str, pl.Schema]) -> Iterator[Diagnostic]:
    """Ask every report its questions about empty tables, which finds columns that are missing or of the wrong type."""
    outline = Outline(**vars(workspace), schemas=schemas)
    for loaded in reports_load(workspace.project).values():
        yield from loaded.diagnostics or items_check(loaded, outline)


def items_check(loaded: ReportFile, outline: Outline) -> Iterator[Diagnostic]:
    for index, item in enumerate(loaded.report.items if loaded.report else []):
        asked = item.exploration()
        # What needs data shows its columns only after its first build.
        if asked is None or not all(name in outline.schemas for name in asked.datasets(outline)):
            continue
        try:
            asked.explore(outline)
        except (PolarsError, DefinitionError, StepError) as error:
            at = error.field if isinstance(error, DefinitionError) else ""
            yield loaded.diagnostic(message_of(error), "items", index, at or ("query" if asked.query else "dataset"))
