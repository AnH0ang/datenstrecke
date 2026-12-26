"""datenstrecke: what steps and notebooks import."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import polars as pl

    from datenstrecke.engine.learning import Model
    from datenstrecke.engine.steps import RunContext as Context

__all__ = ["Context", "Model", "dataset", "model"]


def __getattr__(name: str) -> Any:
    # Loaded on first use, so that the server can import the package without the engine's ML parts.
    if name == "Model":
        from datenstrecke.engine.learning import Model

        return Model
    if name == "Context":
        from datenstrecke.engine.steps import RunContext

        return RunContext
    raise AttributeError(f"module 'datenstrecke' has no attribute {name!r}")


def dataset(reference: str) -> "pl.LazyFrame":
    """The current snapshot of a node, as a LazyFrame."""
    from datenstrecke.engine.session import Session

    return Session.open().dataset(reference)


def model(name: str) -> "Model":
    """The current version of a model."""
    from datenstrecke.engine.session import Session

    return Session.open().model(name)
