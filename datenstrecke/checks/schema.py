from typing import Annotated, Any

from pydantic import Field

from datenstrecke.checks.base import BaseCheck, Subject
from datenstrecke.checks.bounds import Verdict
from datenstrecke.core.dtypes import TypeName, type_parse


class SchemaContract(BaseCheck):
    contract: Annotated[
        dict[str, TypeName],
        Field(alias="schema", min_length=1, description="Columns and types match a pinned contract"),
    ]

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        schema, found = subject.frame.collect_schema(), []
        for column, name in self.contract.items():
            if column not in schema:
                found.append(f"{column} is missing")
            elif schema[column] != type_parse(name):
                found.append(f"{column} is {schema[column]}, expected {name}")
        return Verdict.of(not found, ", ".join(found), len(found))
