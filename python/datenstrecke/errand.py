"""One thing that the engine asks for."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import polars as pl

from datenstrecke.context import Context
from datenstrecke.tracking import Tracker

if TYPE_CHECKING:
    from datenstrecke.learning.model import Model


@dataclass(frozen=True)
class Errand:
    kind: str
    settings: dict[str, Any]
    context: Context
    frames: dict[str, pl.LazyFrame] = field(default_factory=dict)
    models: dict[str, "Model"] = field(default_factory=dict)
    tracker: Tracker = field(default_factory=lambda: Tracker(uri=""))
    tags: dict[str, str] = field(default_factory=dict)
    """What a logged model says about where it comes from."""


@dataclass(frozen=True)
class Answer:
    value: Any = None
    tables: dict[str, pl.LazyFrame] = field(default_factory=dict)
