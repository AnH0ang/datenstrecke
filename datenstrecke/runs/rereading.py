"""Reads a dataset of files again, but only what is different since its last snapshot.

The result is the same as after reading everything, in its rows and in their order. Where that is not certain, because
the columns are other ones now, everything is read.
"""

import logging

import polars as pl

from datenstrecke.connections.types.file_format import WholeFormat
from datenstrecke.connections.types.files import BaseFileConnection
from datenstrecke.connections.types.formats import format_of
from datenstrecke.connections.types.place import Place
from datenstrecke.connections.types.reading import FileCount, Reading
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.hashing import short
from datenstrecke.runs.workspace import Workspace

logger = logging.getLogger("datenstrecke")


def files_read(workspace: Workspace, dataset: str, *, whole: bool = False) -> tuple[pl.LazyFrame, Reading]:
    """The rows of all files at the place of a dataset, and which files these are. `whole` reads each of them."""
    spec = workspace.project.datasets[dataset]
    connection, place = spec.connected(workspace.context), spec.filled(workspace.context)
    if not isinstance(connection, BaseFileConnection):
        raise DefinitionError(f"incremental reads files, and {spec.connection} holds none", field="incremental")
    # They are listed once, and only these are read. A file that comes meanwhile is for the next build.
    files = connection.versions(place)
    if not files:
        raise DefinitionError(f"No file at {place.path}", field="path", code="missing_source")
    way = short([connection.identity(), place.format, place.options, place.file_column])
    before = None if whole else reading_before(workspace, dataset, way)
    if before:
        kept = {name for name, version in files.items() if before.files.get(name) == version}
        frame = frame_joined(workspace, dataset, connection, place, sorted(files), kept) if kept else None
        if frame is not None:
            gone = before.files.keys() - files.keys()
            count = FileCount(read=len(files) - len(kept), kept=len(kept), gone=len(gone))
            logger.info("%s: read %s of %s files", dataset, count.read, len(files))
            return frame, Reading(way=way, files=files, count=count)
    logger.info("%s: read all %s files", dataset, len(files))
    frame = connection.scan_each(place, sorted(files), {})
    return frame, Reading(way=way, files=files, count=FileCount(read=len(files)))


def reading_before(workspace: Workspace, dataset: str, way: str) -> Reading | None:
    """What the current snapshot has read, if its rows can be used again."""
    manifest = workspace.snapshot(dataset)
    found = workspace.store.reading_get(manifest) if manifest else None
    return found if found and found.way == way else None


def frame_joined(
    workspace: Workspace, dataset: str, connection: BaseFileConnection, place: Place, files: list[str], kept: set[str]
) -> pl.LazyFrame | None:
    """The rows of the files that stayed as they were, and the ones of all others. None if they don't fit together."""
    manifest, column = workspace.snapshot(dataset), place.file_column
    assert manifest
    assert column
    before = workspace.store.scan(manifest)
    rows, fresh = before.filter(pl.col(column).is_in(sorted(kept))), [name for name in files if name not in kept]
    if not fresh:
        return rows
    schema, new = before.collect_schema(), connection.scan_each(place, fresh, {})
    found = new.collect_schema()
    if found.names() != schema.names():
        return None
    if found != schema:
        wide = pl.concat([schema.to_frame(), found.to_frame()], how="vertical_relaxed").schema
        guessed = format_of(place.path or "", place.format)
        # A format that holds its types would refuse to read all files together, and so it does.
        if wide != schema or not (isinstance(guessed, WholeFormat) or guessed.name in ("csv", "ndjson")):
            return None
        new = connection.scan_each(place, fresh, dict(schema))
    # Both are in the order of the files, and so is what comes out.
    return rows.merge_sorted(new, key=column)
