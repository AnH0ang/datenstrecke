"""Polars types, written the way Polars prints them."""

import ast
from typing import Annotated, Any

import polars as pl
from pydantic import AfterValidator

SIMPLE = {
    name: getattr(pl, name)
    for name in [
        "Int8",
        "Int16",
        "Int32",
        "Int64",
        "Int128",
        "UInt8",
        "UInt16",
        "UInt32",
        "UInt64",
        "Float32",
        "Float64",
        "Boolean",
        "String",
        "Binary",
        "Date",
        "Time",
        "Datetime",
        "Duration",
        "Categorical",
        "Null",
        "Object",
    ]
}
PARAMETRIC = {**SIMPLE, "Decimal": pl.Decimal, "List": pl.List, "Array": pl.Array, "Enum": pl.Enum}


def type_build(node: ast.expr) -> Any:
    if isinstance(node, ast.Name) and node.id in PARAMETRIC:
        return PARAMETRIC[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in PARAMETRIC:
        args = [type_build(arg) for arg in node.args]
        return PARAMETRIC[node.func.id](*args, **{k.arg: type_build(k.value) for k in node.keywords if k.arg})
    return ast.literal_eval(node)


def type_parse(text: str) -> pl.DataType:
    """`Int64`, `List(String)` or `Datetime(time_unit='us', time_zone='UTC')` as a Polars type."""
    try:
        built = type_build(ast.parse(text, mode="eval").body)
    except (SyntaxError, ValueError, TypeError) as error:
        raise ValueError(f"Unknown Polars type: {text}") from error
    if isinstance(built, type) and issubclass(built, pl.DataType):
        return built()
    if not isinstance(built, pl.DataType):
        raise ValueError(f"Unknown Polars type: {text}")
    return built


def type_check(text: str) -> str:
    type_parse(text)
    return text


TypeName = Annotated[str, AfterValidator(type_check)]
