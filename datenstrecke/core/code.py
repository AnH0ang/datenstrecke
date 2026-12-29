"""Polars calls as text: an op says once what it does, and its code is written down from that."""

import operator
from typing import Any

SIGNS = {
    "add": "+", "sub": "-", "mul": "*", "truediv": "/", "and_": "&", "or_": "|",
    "eq": "==", "ne": "!=", "lt": "<", "le": "<=", "gt": ">", "ge": ">=",
}  # fmt: skip


def query_written(lines: list[str]) -> str:
    """A query in triple quotes, as an argument inside of a function."""
    text = "".join(f"        {line}\n" for line in lines)
    return '"""\n' + text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"') + '    """'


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


for name, sign in SIGNS.items():
    plain = name.strip("_")
    setattr(Code, f"__{plain}__", lambda left, right, sign=sign: Code(f"({left!r} {sign} {right!r})"))
    if hasattr(operator, f"i{plain}"):
        setattr(Code, f"__r{plain}__", lambda right, left, sign=sign: Code(f"({left!r} {sign} {right!r})"))
