"""What the texts in an op name. The form in the Studio offers what fits the `format` of a field."""

from typing import Annotated, Any

from pydantic import BeforeValidator, Field

from datenstrecke.engine.expressions import Context, Scalar, literal
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.names import Name

Column = Annotated[str, Field(json_schema_extra={"format": "column"})]
OtherColumn = Annotated[str, Field(json_schema_extra={"format": "other_column"})]
"""A column of the input that is joined."""
NewColumn = Annotated[str, Field(min_length=1, json_schema_extra={"format": "new_column"})]
Expression = Annotated[str, Field(json_schema_extra={"format": "expression"})]
Condition = Annotated[str, Field(json_schema_extra={"format": "condition"})]
Pattern = Annotated[str, Field(min_length=1, json_schema_extra={"format": "pattern"})]
InputPort = Annotated[str, Field(json_schema_extra={"format": "input"})]
OutputPort = Annotated[Name, Field(json_schema_extra={"format": "output"})]

Columns = Annotated[list[Column], Field(min_length=1)]
Order = Annotated[
    list[Annotated[str, Field(json_schema_extra={"format": "order"})]],
    BeforeValidator(lambda value: [value] if isinstance(value, str) else value),
]
"""Terms such as `spend DESC NULLS LAST`."""


class Computed(BaseSpec):
    expr: Expression = Field(description="A Polars SQL expression, such as the name of a column")


type Given = bool | int | float | str | Computed | None
"""A fixed value, or one that an expression gives for each row."""


def given_sql(value: Given, context: Context) -> str:
    if isinstance(value, Computed):
        return context.render(value.expr)
    found: Scalar | None = context.resolve(value)
    return "NULL" if found is None else literal(found)


def unset(value: Any) -> bool:
    """Leaves a field that came later out of the definition, so that older flows keep their fingerprints."""
    return value is None or value == ""
