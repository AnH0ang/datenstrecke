"""How much each feature moves the prediction of a row: Shapley values, for any model.

A row is turned into a typical one feature by feature, in a random order. What the prediction changes at each feature
is its share, averaged over several orders. The shares of a row always add up to its distance from the average.
"""

import random
from collections.abc import Callable
from typing import Any

import polars as pl

ORDERS = 16
"""More orders give steadier values and take that many times as long."""


def contributions(
    outputs: Callable[[pl.DataFrame], Any], rows: pl.DataFrame, typical: pl.DataFrame, orders: int = ORDERS
) -> tuple[Any, Any]:
    """The average output, and the shares by row, feature and output.

    `outputs` gives one row of numbers per row. `typical` are rows to compare with, and has the same columns.
    """
    import numpy

    # Rows from the lowest output to the highest stand for all of them better than as many random ones.
    ranked = typical[numpy.argsort(outputs(typical)[:, 0], kind="stable")]
    others = ranked[[int((order + 0.5) / orders * ranked.height) for order in range(orders)]]
    starts = outputs(others)
    names, chance, order = rows.columns, random.Random(0), []
    shares = numpy.zeros((rows.height, len(names), starts.shape[1]))
    for index, other in enumerate(others.iter_rows(named=True)):
        # Every second order is the one before it backwards, which cancels much of the chance.
        order = order[::-1] if index % 2 else chance.sample(names, len(names))
        steps = [
            rows.with_columns(pl.lit(other[name], dtype=rows.schema[name]).alias(name) for name in order[taken:])
            for taken in range(1, len(names) + 1)
        ]
        found = outputs(pl.concat(steps)).reshape(len(names), rows.height, -1)
        before = numpy.concatenate([numpy.broadcast_to(starts[index], found[:1].shape), found[:-1]])
        shares[:, [names.index(name) for name in order]] += (found - before).swapaxes(0, 1)
    return starts.mean(axis=0), shares / orders
