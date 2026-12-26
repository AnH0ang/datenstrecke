"""Variables, typed literals and the purity rule. Expressions are Polars SQL."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from datenstrecke.engine.errors import DefinitionError

VARIABLE = re.compile(r"\$\{\s*([a-z]+)\.([a-z][a-z0-9_]*)\s*\}")
LITERAL = re.compile(r"'(?:[^']|'')*'")
IMPURE = re.compile(r"\b(NOW|RANDOM|CURRENT_DATE|CURRENT_TIMESTAMP|CURRENT_TIME|LOCALTIMESTAMP)\b", re.IGNORECASE)

type Scalar = str | int | float | bool | date | datetime
type Frames = dict[str, pl.LazyFrame]


def literal(value: Scalar) -> str:
    """A Python value as a typed SQL literal, so a value can never inject expression code."""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, datetime):
        return f"CAST('{value.isoformat(sep=' ')}' AS TIMESTAMP)"
    if isinstance(value, date):
        return f"DATE '{value.isoformat()}'"
    return "'" + value.replace("'", "''") + "'"


def variables_in(value: Any) -> set[str]:
    """Every `namespace.name` that a definition mentions."""
    if isinstance(value, str):
        return {f"{space}.{name}" for space, name in VARIABLE.findall(value)}
    if isinstance(value, Mapping):
        return {found for item in value.values() for found in variables_in(item)}
    if isinstance(value, list | tuple):
        return {found for item in value for found in variables_in(item)}
    return set()


@dataclass(frozen=True)
class Context:
    """What a definition may refer to while it compiles."""

    run_date: date
    environment: str = "dev"
    params: dict[str, Scalar] = field(default_factory=dict)
    connections: Mapping[str, Any] = field(default_factory=dict)
    models: Mapping[str, Any] = field(default_factory=dict)
    root: Path | None = None

    def value(self, name: str) -> Scalar:
        if name == "run.date":
            return self.run_date
        space, key = name.split(".", 1)
        if space != "params":
            raise DefinitionError(f"Unknown variable ${{{name}}}. Use ${{params.name}} or ${{run.date}}")
        if key not in self.params:
            raise DefinitionError(f"Unknown parameter {key}. The manifest defines: {', '.join(self.params) or 'none'}")
        return self.params[key]

    def render(self, expression: str) -> str:
        """A Polars SQL expression with its variables as typed literals."""
        impure = IMPURE.search(LITERAL.sub("''", expression))
        if impure:
            raise DefinitionError(
                f"{impure.group(1).upper()} is not allowed, because a build must give the same result each time. "
                "Use ${run.date}"
            )
        return VARIABLE.sub(lambda match: literal(self.value(f"{match[1]}.{match[2]}")), expression)

    def text(self, template: str) -> str:
        """A path or a file name with its variables as text."""
        return VARIABLE.sub(lambda match: str(self.value(f"{match[1]}.{match[2]}")), template)

    def resolve(self, value: Any) -> Any:
        """Parameters of a step. A value that is one variable keeps the type of the variable."""
        if isinstance(value, str):
            whole = VARIABLE.fullmatch(value)
            return self.value(f"{whole[1]}.{whole[2]}") if whole else self.text(value)
        if isinstance(value, Mapping):
            return {key: self.resolve(item) for key, item in value.items()}
        if isinstance(value, list | tuple):
            return [self.resolve(item) for item in value]
        return value
