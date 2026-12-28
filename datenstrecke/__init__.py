"""datenstrecke: what steps and notebooks import."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import polars as pl

    from datenstrecke.engine.functions import (
        across,
        compare_rows,
        date_shift,
        distance,
        distinct,
        fill_typical,
        hash_text,
        join_area,
        join_fuzzy,
        join_near,
        join_where,
        mask_text,
        resample,
        sample,
        unpack,
        url_param,
        url_part,
        with_sql,
        working_days,
    )
    from datenstrecke.engine.learning.model import Model
    from datenstrecke.engine.steps.context import RunContext as Context

type Loss = float
"""What a function returns that measures a model, when less is better."""

__all__ = [
    "Context",
    "Loss",
    "Model",
    "across",
    "compare_rows",
    "dataset",
    "date_shift",
    "distance",
    "distinct",
    "fill_typical",
    "hash_text",
    "join_area",
    "join_fuzzy",
    "join_near",
    "join_where",
    "mask_text",
    "model",
    "resample",
    "sample",
    "unpack",
    "url_param",
    "url_part",
    "with_sql",
    "working_days",
]


def __getattr__(name: str) -> Any:
    # Loaded on first use, so that the server can import the package without the engine's ML parts.
    if name == "Model":
        from datenstrecke.engine.learning.model import Model

        return Model
    if name == "Context":
        from datenstrecke.engine.steps.context import RunContext

        return RunContext
    if name in __all__:
        from datenstrecke.engine import functions

        return getattr(functions, name)
    raise AttributeError(f"module 'datenstrecke' has no attribute {name!r}")


def dataset(name: str) -> "pl.LazyFrame":
    """The current snapshot of a dataset, as a LazyFrame."""
    from datenstrecke.engine.session import Session

    return Session.open().dataset(name)


def model(name: str) -> "Model":
    """The current version of a model."""
    from datenstrecke.engine.session import Session

    return Session.open().model(name)
