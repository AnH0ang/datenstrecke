from typing import Annotated, Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Check, Subject, Verdict
from datenstrecke.engine.dtypes import TypeName, type_parse


class SchemaContract(Check):
    contract: Annotated[
        dict[str, TypeName],
        Field(alias="schema", min_length=1, description="Columns and types match a pinned contract"),
    ]

    def differences(self, schema: pl.Schema) -> list[str]:
        found = []
        for column, name in self.contract.items():
            if column not in schema:
                found.append(f"{column} is missing")
            elif schema[column] != type_parse(name):
                found.append(f"{column} is {schema[column]}, expected {name}")
        return found

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        found = self.differences(subject.schema)
        return Verdict(not found, ", ".join(found), float(len(found)))
