from dataclasses import dataclass

from datenstrecke.engine.dataset import Kind

DATA = "data"
"""The port of the main table, on both sides."""
OTHER = "other"
"""The port of the second table of a join."""


@dataclass(frozen=True)
class Port:
    """An input of a transform. A kind of None takes what the code asks for."""

    kind: Kind | None = "table"
    required: bool = True


@dataclass(frozen=True)
class Signature:
    """The ports of a transform, as far as its definition tells."""

    inputs: dict[str, Port]
    outputs: dict[str, Kind] | None
    """None means that only the code knows."""
    more: Port | None = None
    """What an input with another name must be. None means that no other input may be named."""
    spare: tuple[str, ...] = ()
    """Outputs that need no dataset. Without one, their rows are not written."""
