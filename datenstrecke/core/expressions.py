"""Variables, typed literals and the purity rule. Expressions are Polars SQL."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import polars as pl

from datenstrecke.core.exceptions import DefinitionError

VARIABLE = re.compile(r"\$\{\s*([a-z]+)\.([a-z][a-z0-9_]*)\s*\}")

type Scalar = str | int | float | bool | date | datetime
type Frames = dict[str, pl.LazyFrame]


def literal(value: Scalar) -> str:
    """A Python value as a typed SQL literal, so a value can never inject expression code."""
    match value:
        case bool():
            return "TRUE" if value else "FALSE"
        case int() | float():
            return repr(value)
        case datetime():
            return f"CAST('{value.isoformat(sep=' ')}' AS TIMESTAMP)"
        case date():
            return f"DATE '{value.isoformat()}'"
        case _:
            return "'" + value.replace("'", "''") + "'"


def quoted(name: str) -> str:
    """The name of a column as SQL."""
    return '"' + name.replace('"', '""') + '"'


def variables_in(definition: Any) -> set[str]:
    """Every `namespace.name` that a definition mentions."""
    return {f"{space}.{name}" for space, name in VARIABLE.findall(json.dumps(definition, default=str))}


@dataclass(frozen=True)
class Context:
    """What a definition may refer to while it compiles."""

    run_date: date
    environment: str = "dev"
    params: dict[str, Scalar] = field(default_factory=dict)
    connections: Mapping[str, Any] = field(default_factory=dict)
    models: Mapping[str, Any] = field(default_factory=dict)
    """The models that the transform reads, by port."""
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
        if not expression.strip():
            raise DefinitionError("The expression is empty")
        code = re.sub(r"'(?:[^']|'')*'", "''", expression)
        impure = re.search(
            r"\b(NOW|RANDOM|CURRENT_DATE|CURRENT_TIMESTAMP|CURRENT_TIME|LOCALTIMESTAMP)\b", code, re.IGNORECASE
        )
        if impure:
            raise DefinitionError(
                f"{impure[1].upper()} is not allowed, because a build must give the same result each time. "
                "Use ${run.date}"
            )
        return VARIABLE.sub(lambda match: literal(self.value(f"{match[1]}.{match[2]}")), expression)

    def text(self, template: str) -> str:
        """A path or a file name with its variables as text."""
        return VARIABLE.sub(lambda match: str(self.value(f"{match[1]}.{match[2]}")), template)

    def resolve(self, value: Any) -> Any:
        """Parameters of a step. A value that is one variable keeps the type of the variable."""
        match value:
            case str():
                whole = VARIABLE.fullmatch(value)
                return self.value(f"{whole[1]}.{whole[2]}") if whole else self.text(value)
            case dict():
                return {key: self.resolve(item) for key, item in value.items()}
            case list() | tuple():
                return [self.resolve(item) for item in value]
            case _:
                return value
