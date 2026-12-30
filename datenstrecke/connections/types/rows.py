"""The databases that take rows. SQLAlchemy creates their tables."""

from abc import ABC
from secrets import token_hex
from typing import Any, ClassVar

import polars as pl
import polars.selectors as cs

from datenstrecke.connections.types.column_types import column_type
from datenstrecke.connections.types.drivers import BaseDriverConnection
from datenstrecke.connections.types.merging import STAGE, merge_statements
from datenstrecke.connections.types.tunneled import BaseTunneledConnection

BATCH = 10_000


class BaseRowsConnection(BaseDriverConnection, BaseTunneledConnection, ABC):
    stage: ClassVar[str] = STAGE
    stage_prefixes: ClassVar[list[str]] = ["TEMPORARY"]
    """What makes the table for new rows a temporary one, besides its name."""

    def write(self, frame: pl.DataFrame, table: str, mode: str) -> None:
        target = self.shape(frame, table)
        with self.engine().begin() as connection:
            if mode == "replace":
                target.drop(connection, checkfirst=True)
            target.create(connection, checkfirst=True)
            self.insert(connection, target, storable(frame))

    def merge(self, frame: pl.DataFrame, table: str, keys: list[str]) -> None:
        # The name is a new one each time, because in Oracle everybody sees the table, though not its rows.
        name = f"{self.stage}_{token_hex(4)}"
        target, stage = self.shape(frame, table), self.shape(frame, name, prefixes=self.stage_prefixes)
        with self.engine().connect() as connection:
            # Creating and dropping a table ends a transaction in some databases, so both stay outside of it.
            target.create(connection, checkfirst=True)
            stage.create(connection)
            connection.commit()
            try:
                self.insert(connection, stage, storable(frame))
                for statement in self.merging(connection, target, stage, keys):
                    connection.execute(statement)
                connection.commit()
            finally:
                connection.rollback()
                stage.drop(connection)
                connection.commit()

    def merging(self, connection: Any, target: Any, stage: Any, keys: list[str]) -> list[Any]:
        """The statements that bring the rows of the stage into the table."""
        return merge_statements(target, stage, keys)

    def shape(self, frame: pl.DataFrame, table: str, **options: Any) -> Any:
        """A table for the rows, as SQLAlchemy describes it."""
        from sqlalchemy import Column, MetaData, Table

        schema, _, name = table.rpartition(".")
        columns = [Column(values.name, column_type(values)) for values in frame]
        return Table(name, MetaData(), *columns, schema=schema or None, **options)

    def engine(self) -> Any:
        from sqlalchemy import NullPool, create_engine

        self.driver()
        return create_engine(
            f"{self.dialect}+{self.module}://", creator=self.connect, poolclass=NullPool, hide_parameters=True
        )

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
