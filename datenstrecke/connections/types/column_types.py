"""The column of a database table that holds the values of a Polars column without a loss."""

from typing import Any

import polars as pl

from datenstrecke.core.exceptions import DefinitionError

SHORT = 4000
"""Oracle compares, sorts and groups by text up to this many bytes. Longer text is a large object there."""


def column_type(values: pl.Series) -> Any:
    from sqlalchemy import types
    from sqlalchemy.dialects import mssql, mysql, oracle

    dtype = values.dtype
    if dtype in (pl.Int64, pl.UInt32):
        return types.BigInteger()
    if dtype in (pl.UInt64, pl.Int128):
        return types.Numeric(38 if dtype == pl.Int128 else 20, 0)
    if dtype.is_integer():
        return types.Integer().with_variant(oracle.NUMBER(10), "oracle")
    if dtype.is_float():
        return types.Double().with_variant(oracle.BINARY_DOUBLE(), "oracle")
    if isinstance(dtype, pl.Decimal):
        return types.Numeric(dtype.precision, dtype.scale)
    if dtype == pl.Boolean:
        return types.Boolean()
    if dtype == pl.Date:
        return types.Date()
    if dtype == pl.Time:
        return types.Time().with_variant(mysql.TIME(fsp=6), "mysql")
    if isinstance(dtype, pl.Datetime):
        exact = mssql.DATETIMEOFFSET(6) if dtype.time_zone else mssql.DATETIME2(6)
        moment = types.TIMESTAMP(timezone=bool(dtype.time_zone))
        return moment.with_variant(mysql.DATETIME(fsp=6), "mysql").with_variant(exact, "mssql")
    if dtype == pl.Binary:
        return types.LargeBinary().with_variant(mysql.LONGBLOB(), "mysql").with_variant(mssql.VARBINARY("max"), "mssql")
    if dtype in (pl.String, pl.Categorical, pl.Enum, pl.Null):
        text = types.Text().with_variant(mysql.LONGTEXT(), "mysql").with_variant(mssql.NVARCHAR(None), "mssql")
        long = values.cast(pl.String).str.len_bytes().gt(SHORT).any()
        return text if long else text.with_variant(oracle.VARCHAR2(SHORT), "oracle")
    raise DefinitionError(f"No column of a database holds {values.name}, which is {dtype}. Convert it first")
