from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Node:
    """A node as a library stores it."""

    value: float | None
    rows: int | None = None
    label: str = ""
    column: int | None = None
    """The prepared column that decides. None for a leaf."""
    at: float = 0
    """Rows up to this value go left."""
    among: tuple[int, ...] = ()
    """Of a column with categories: rows with one of these go left, whatever `at` says."""
    strict: bool = False
    """Rows with exactly this value go right."""
    left: int = 0
    right: int = 0


class BaseTreeReader(ABC):
    """Finds the trees of the estimators of one library."""

    unit: str = "score"

    @abstractmethod
    def matches(self, estimator: Any) -> bool: ...

    @abstractmethod
    def count(self, estimator: Any) -> int:
        """How many trees it has."""

    @abstractmethod
    def nodes(self, estimator: Any, number: int) -> list[Node]:
        """The nodes of one tree. The first one is the root."""
