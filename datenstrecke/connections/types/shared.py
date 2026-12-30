"""Datasets of other projects on the same server. They need no connection, because the server knows where they are."""

from collections.abc import Mapping
from typing import Any, ClassVar, Literal

import fsspec
import polars as pl
from pydantic import BaseModel

from datenstrecke.connections.types.base import BaseConnection, Entry
from datenstrecke.connections.types.place import Place
from datenstrecke.core.exceptions import DefinitionError

SHARED = "@shared"
"""The name under which a context has them. No connection can be called like that."""


class SharedSnapshot(BaseModel):
    """What the server says about a dataset that another project shares with this one."""

    fingerprint: str = ""
    """Its current snapshot in `prod`. Empty as long as there is none."""
    file: str = ""
    """Where the rows are."""
    comes_from: list[str] = []
    """The datasets of this project that it is made of, if there are any."""
    notice: str = ""
    """What its readers should know, such as that it is deprecated."""


class SharedDatasets(BaseConnection):
    """All of them, by `PROJECT/DATASET`. Each is read in place, and its fingerprint says when it has changed."""

    # Without a registry of its own, it would be a type of connection that somebody can make, with any file in it.
    registry: ClassVar[dict[str, Any]] = {}
    type: Literal["shared"] = "shared"
    snapshots: Mapping[str, SharedSnapshot] = {}

    def identity(self) -> str:
        return "shared"

    def known(self, place: Place) -> SharedSnapshot:
        found = self.snapshots.get(place.dataset or "")
        if found is None:
            # It says the same about a project that does not exist, one that shares nothing, and one that shares others.
            text = f"No project shares {place.dataset} with this one"
            raise DefinitionError(
                f"{text}. Its project has to name this one in `shared`, on main", field="dataset", code="not_shared"
            )
        return found

    def scan(self, place: Place) -> pl.LazyFrame:
        found = self.known(place)
        if not found.file:
            raise DefinitionError(
                f"{place.dataset} has no snapshot in prod yet", field="dataset", code="missing_source"
            )
        files, path = fsspec.core.url_to_fs(found.file)
        if not files.exists(path):
            # Polars would name the file, and where another project keeps its data is nobody's business.
            message = f"The snapshot of {place.dataset} is gone. Its project has to build it again"
            raise DefinitionError(message, field="dataset", code="missing_source")
        return pl.scan_parquet(found.file)

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        raise DefinitionError("A dataset of another project can only be read", field="dataset")

    def exists(self, place: Place) -> bool:
        return bool(self.known(place).fingerprint)

    def state(self, place: Place) -> str:
        # An empty state would mean that nobody can tell, and `refresh` would decide.
        return self.known(place).fingerprint or "nothing"

    def browse(self, prefix: str = "") -> list[Entry]:
        return []
