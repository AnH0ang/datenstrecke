"""Reads a file that somebody made by hand, so that a model can score its rows."""

from importlib.util import find_spec
from io import BytesIO
from typing import Any

import polars as pl
from polars.exceptions import PolarsError

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.model import Model


def sheet_read(content: bytes, ending: str, model: Model) -> pl.DataFrame:
    """The rows of a CSV, Excel or Parquet file, with the features in the types that the model learned from."""
    kinds = {name: type_parse(model.schema[name]) for name in model.features if name in model.schema}
    # A code such as 0815 loses its zero when it is read as a number.
    texts = {name: pl.String for name, kind in kinds.items() if kind in (pl.String, pl.Categorical, pl.Enum)}
    try:
        frame = {"csv": csv_read, "xlsx": excel_read, "parquet": parquet_read}[ending](content, texts)
    except PolarsError as error:
        raise StepError(f"The file cannot be read: {str(error).split('\n')[0]}") from error
    missing = [name for name in model.features if name not in frame.columns]
    if missing:
        raise StepError(f"The model needs the columns {', '.join(missing)}, which are not in the file")
    return frame.with_columns(typed(frame[name], kind) for name, kind in kinds.items())


def csv_read(content: bytes, texts: dict[str, Any]) -> pl.DataFrame:
    return pl.read_csv(
        content,
        separator=separator_of(content),
        schema_overrides=texts,
        try_parse_dates=True,
        infer_schema_length=10_000,
    )


def separator_of(content: bytes) -> str:
    """Excel writes a semicolon where the comma belongs to the numbers."""
    head = content.split(b"\n", 1)[0]
    return max(",;\t", key=lambda sign: head.count(sign.encode()))


def excel_read(content: bytes, texts: dict[str, Any]) -> pl.DataFrame:
    engines = {"fastexcel": "calamine", "openpyxl": "openpyxl"}
    engine: Any = next((engine for package, engine in engines.items() if find_spec(package)), None)
    if engine is None:
        raise StepError("Excel files need the package fastexcel in the project. Upload a CSV or Parquet file instead")
    return pl.read_excel(BytesIO(content), engine=engine)


def parquet_read(content: bytes, texts: dict[str, Any]) -> pl.DataFrame:
    return pl.read_parquet(content)


def typed(column: pl.Series, kind: pl.DataType) -> pl.Series:
    """A column in the type that the model learned from. The first value that does not fit is named."""
    try:
        if column.dtype == pl.String and kind.is_temporal():
            return column.str.to_datetime().cast(kind)
        if column.dtype == pl.String and kind == pl.Boolean:
            return column.str.to_lowercase().replace_strict({"true": True, "false": False, "1": True, "0": False})
        # Whole numbers can arrive as 3.0, so they pass through a number first.
        return column.cast(pl.Float64).cast(kind) if kind.is_numeric() else column.cast(kind)
    except PolarsError as error:
        known = column.drop_nulls()
        loose = known.cast(pl.Float64 if kind.is_numeric() else kind, strict=False)
        wrong = known.filter(loose.is_null()).first()
        raise StepError(
            f"{wrong if wrong is not None else known.first()} is no value for {column.name}, which is {kind}"
        ) from error
