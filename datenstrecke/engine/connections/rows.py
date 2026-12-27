"""The databases that take rows. SQLAlchemy creates their tables."""

from abc import ABC
from typing import Any

import polars as pl
import polars.selectors as cs

from datenstrecke.engine.connections.column_types import column_type
from datenstrecke.engine.connections.drivers import BaseDriverConnection

BATCH = 10_000


class BaseRowsConnection(BaseDriverConnection, ABC):
    def write(self, frame: pl.DataFrame, table: str, mode: str) -> None:
        from sqlalchemy import Column, MetaData, NullPool, Table, create_engine

        self.driver()
        schema, _, name = table.rpartition(".")
        columns = [Column(values.name, column_type(values)) for values in frame]
        target = Table(name, MetaData(), *columns, schema=schema or None)
        engine = create_engine(
            f"{self.dialect}+{self.module}://", creator=self.connect, poolclass=NullPool, hide_parameters=True
        )
        with engine.begin() as connection:
            if mode == "replace":
                target.drop(connection, checkfirst=True)
            target.create(connection, checkfirst=True)
            self.insert(connection, target, storable(frame))

    def insert(self, connection: Any, target: Any, frame: pl.DataFrame) -> None:
        for part in frame.iter_slices(BATCH):
            connection.execute(target.insert(), part.to_dicts())


def storable(frame: pl.DataFrame) -> pl.DataFrame:
    """Values that every driver takes. These databases have no NaN, and not all of them have time zones."""
    return frame.with_columns(
        cs.float().fill_nan(None),
        cs.by_dtype(pl.UInt64, pl.Int128).cast(pl.Decimal(38, 0)),
        cs.datetime(time_zone="*").dt.convert_time_zone("UTC"),
        (cs.categorical() | cs.enum()).cast(pl.String),
    )
