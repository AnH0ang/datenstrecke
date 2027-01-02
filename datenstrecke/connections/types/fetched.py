"""Files on a server that Polars has no way to. They are copied to this machine and read here."""

import atexit
import shutil
from abc import ABC
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from typing import Any

import polars as pl

from datenstrecke.connections.types.file_format import Format, Options, Storage
from datenstrecke.connections.types.files import BaseFileConnection
from datenstrecke.connections.types.formats import format_of
from datenstrecke.connections.types.local import Local
from datenstrecke.connections.types.place import Place
from datenstrecke.core.exceptions import DefinitionError


def folder_new() -> Path:
    """An empty folder for copies, which goes away with this process."""
    folder = Path(mkdtemp(prefix="datenstrecke-"))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    return folder


class BaseFetchedConnection(BaseFileConnection, ABC):
    def scan(self, place: Place) -> pl.LazyFrame:
        return self.fetched(place, None)

    def head(self, place: Place, rows: int) -> pl.LazyFrame:
        return self.fetched(place, rows).head(rows)

    def fetched(self, place: Place, rows: int | None) -> pl.LazyFrame:
        """All files at a place. For a few rows, only as many as it takes."""
        self.single(place)
        names = [name for name, _ in self.listing(place.path or "")]
        if not names:
            raise DefinitionError(f"No file at {place.path}", field="path", code="missing_source")
        files, count, folder = self.filesystem()[0], 0, folder_new()
        copies = Local(root=str(folder))
        for name in names:
            path = self.relative(name)
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            files.get_file(name, str(folder / path))
            if rows is not None:
                one = place.model_copy(update={"path": path, "file_column": None})
                count += copies.scan(one).select(pl.len()).collect().item()
                if count >= rows:
                    break
        return copies.scan(place)

    def scan_each(self, place: Place, paths: list[str], types: Mapping[str, Any]) -> pl.LazyFrame:
        """Only the files that are named are copied."""
        self.single(place)
        files, folder = self.filesystem()[0], folder_new()
        for path in paths:
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            files.get_file(f"{self.filesystem()[1].rstrip('/')}/{path}", str(folder / path))
        return Local(root=str(folder)).scan_each(place, paths, types)

    def start(self, path: str, size: int | None) -> bytes:
        folder = folder_new()
        self.filesystem()[0].get_file(f"{self.filesystem()[1].rstrip('/')}/{path}", str(folder / "file"))
        with (folder / "file").open("rb") as file:
            return file.read(size if size is not None else -1)

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        self.single(place)
        super().sink(frame, place)

    def put(self, frame: pl.LazyFrame, path: str, found: Format, options: Options) -> None:
        """Straight to its name. The server puts it there when it is complete, and links to the file go on working."""
        with TemporaryDirectory(prefix="datenstrecke-") as folder:
            found.sink(frame, f"{folder}/rows", options, Storage())
            self.filesystem()[0].put_file(f"{folder}/rows", path)

    def single(self, place: Place) -> None:
        if not place.path:
            raise DefinitionError(f"A connection of the type {self.type} takes a path", field="path")
        if (found := format_of(place.path, place.format)).folder:
            message = f"{found.name} is a folder of files that change together. A connection of the type {self.type}"
            raise DefinitionError(f"{message} takes single files", field="format")
