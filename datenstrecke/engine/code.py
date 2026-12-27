"""Polars calls as text: an op says once what it does, and its code is written down from that."""

import operator
from functools import partialmethod
from typing import Any

SIGNS = {
    "add": "+", "sub": "-", "mul": "*", "truediv": "/", "and_": "&", "or_": "|",
    "eq": "==", "ne": "!=", "lt": "<", "le": "<=", "gt": ">", "ge": ">=",
}  # fmt: skip


class Code:
    """Stands in for Polars or for a frame, and writes down what is done with it."""

    def __init__(self, text: str) -> None:
        self.text = text

    def __repr__(self) -> str:
        return self.text

    def __getattr__(self, name: str) -> "Code":
        return Code(f"{self}.{name}")

    def __call__(self, *values: Any, **options: Any) -> "Code":
        return Code(f"{self}({', '.join([*map(repr, values), *(f'{key}={item!r}' for key, item in options.items())])})")

    def __invert__(self) -> "Code":
        return Code(f"~{self}")


def infix(left: Any, right: Any, sign: str) -> Code:
    return Code(f"({left!r} {sign} {right!r})")


def infix_reflected(right: Any, left: Any, sign: str) -> Code:
    return infix(left, right, sign)


for name, sign in SIGNS.items():
    plain = name.strip("_")
    setattr(Code, f"__{plain}__", partialmethod(infix, sign=sign))
    if hasattr(operator, f"i{plain}"):
        setattr(Code, f"__r{plain}__", partialmethod(infix_reflected, sign=sign))
