from collections.abc import Mapping
from typing import Any

import polars as pl

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError


def unpack(frame: pl.LazyFrame, column: str, fields: Mapping[str, str] | None = None, prefix: str = "") -> pl.LazyFrame:
    """Fields of an object as columns. An object is a struct, or JSON text, which has to say its fields and types.

    A field inside another one is written with dots, as in `address.city`.
    """
    dtype = frame.collect_schema().get(column)
    if not fields and isinstance(dtype, pl.Struct):
        fields = {field.name: "" for field in dtype.fields}
    if not fields:
        raise DefinitionError(f"{column} is no struct. Say which fields of the text to take, and their types")
    return frame.with_columns(
        field_read(pl.col(column), dtype, path, type_name).alias(prefix + path.replace(".", "_"))
        for path, type_name in fields.items()
    )


def field_read(column: pl.Expr, dtype: Any, path: str, type_name: str) -> pl.Expr:
    if isinstance(dtype, pl.Struct):
        for part in path.split("."):
            column = column.struct.field(part)
        return column.cast(type_parse(type_name)) if type_name else column
    return text_read(column.str.json_path_match(f"$.{path}"), type_parse(type_name))


def text_read(text: pl.Expr, dtype: pl.DataType) -> pl.Expr:
    """A value of a JSON text as a type. One that does not fit becomes null."""
    if dtype == pl.Boolean:
        return text.replace_strict(["true", "false"], [True, False], default=None, return_dtype=pl.Boolean)
    if isinstance(dtype, pl.Date | pl.Datetime | pl.Time):
        return text.str.strptime(dtype, strict=False)
    return text.str.json_decode(dtype) if dtype.is_nested() else text.cast(dtype, strict=False)
