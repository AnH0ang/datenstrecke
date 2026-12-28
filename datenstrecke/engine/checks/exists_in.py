from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Subject
from datenstrecke.engine.checks.base_rows import BaseRowCheck
from datenstrecke.engine.checks.bounds import Verdict, counted
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.family import BaseSpec


class Key(BaseSpec):
    """Such as: every trip starts at a station that the table of the stations has."""

    dataset: str = Field(description="The dataset that has every value")
    columns: dict[str, str] = Field(min_length=1, description="A column to the one in the other dataset")


class ExistsIn(BaseRowCheck):
    waits = True
    exists_in: Key = Field(description="Every value exists in another dataset")

    def label(self) -> str:
        return f"exists_in: {', '.join(self.exists_in.columns)} in {self.exists_in.dataset}"

    def reference(self) -> str:
        return self.exists_in.dataset

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"rows": pl.len()}

    def trial(self, subject: Subject) -> None:
        subject.frame.select(list(self.exists_in.columns)).collect()
        if self.reference() in subject.references:
            self.violations(subject).collect()

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        if self.reference() not in subject.references:
            # A promise that nobody can check is not kept.
            return Verdict("failed", f"{self.reference()} has no snapshot to compare with")
        broken = self.violations(subject).select(pl.len()).collect(engine="streaming").item()
        found = f"{counted(broken, 'row has', 'rows have')} no match in {self.reference()}" if broken else ""
        return self.judged(found, broken, values["rows"])

    def violations(self, subject: Subject) -> pl.LazyFrame:
        """A row with a null in one of the columns points at nothing, and breaks no rule."""
        reference = subject.references.get(self.reference())
        if reference is None:
            raise StepError(f"{self.reference()} has no snapshot to compare with")
        own, other = list(self.exists_in.columns), list(self.exists_in.columns.values())
        return subject.frame.drop_nulls(own).join(reference, left_on=own, right_on=other, how="anti")
