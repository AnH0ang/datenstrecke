from typing import Any, Literal

from datenstrecke.spec import BaseSpec


class Place(BaseSpec):
    """Where a dataset lives outside the store, and how it is read or written there. Its variables are filled in."""

    path: str | None = None
    table: str | None = None
    query: str | None = None
    format: str | None = None
    options: dict[str, Any] = {}
    """Arguments for the Polars reader or writer."""
    mode: Literal["replace", "append", "merge"] = "replace"
    keys: list[str] = []
