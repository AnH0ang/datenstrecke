import polars as pl

from datenstrecke.core.exceptions import StepError


class EmptyAnswer(StepError):
    """A web service has no rows today, and does not say which columns they would have. The dataset may know them."""

    def __init__(self, header: pl.Schema) -> None:
        super().__init__(
            "The answer has no rows, so nobody can tell its columns. "
            "Name them in a schema check of the dataset, such as schema: {id: Int64}"
        )
        self.header = header
        """The columns that a table names above its rows. A CSV without rows makes each of them a text."""

    def table(self, known: pl.Schema) -> pl.LazyFrame:
        """A table without rows. `known` are the columns that the dataset should have."""
        if self.header:
            types = {
                name: known.get(name, dtype) if dtype == pl.String else dtype for name, dtype in self.header.items()
            }
            return pl.LazyFrame(schema=types)
        if known:
            return pl.LazyFrame(schema=known)
        raise self
