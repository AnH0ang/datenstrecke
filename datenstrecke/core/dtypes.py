"""Polars types, written the way Polars prints them."""

import ast
from typing import Annotated, Any

import polars as pl
from pydantic import AfterValidator

TYPES = {name: value for name, value in vars(pl).items() if isinstance(value, type) and issubclass(value, pl.DataType)}


def type_build(node: ast.expr) -> Any:
    match node:
        case ast.Name(id=name):
            return TYPES[name]
        case ast.Call(func=ast.Name(id=name), args=args, keywords=keywords):
            named = {keyword.arg: type_build(keyword.value) for keyword in keywords if keyword.arg}
            return TYPES[name](*map(type_build, args), **named)
        case _:
            return ast.literal_eval(node)


def type_parse(text: str) -> pl.DataType:
    """`Int64`, `List(String)` or `Datetime(time_unit='us', time_zone='UTC')` as a Polars type."""
    try:
        built = type_build(ast.parse(text, mode="eval").body)
        found = built() if isinstance(built, type) else built
    except (SyntaxError, ValueError, TypeError, KeyError) as error:
        raise ValueError(f"Unknown Polars type: {text}") from error
    if not isinstance(found, pl.DataType):
        raise ValueError(f"Unknown Polars type: {text}")
    return found


def type_check(text: str) -> str:
    type_parse(text)
    return text


TypeName = Annotated[str, AfterValidator(type_check)]
