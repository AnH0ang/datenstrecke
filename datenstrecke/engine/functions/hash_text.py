from hashlib import sha256

import polars as pl


def hash_text(column: pl.Expr, salt: str = "") -> pl.Expr:
    """The SHA-256 hash of the salt followed by the value as text. Polars promises no stable hash of its own."""

    def digests(values: pl.Series) -> pl.Series:
        found = [None if value is None else sha256(f"{salt}{value}".encode()).hexdigest() for value in values]
        return pl.Series(values.name, found, dtype=pl.String)

    return column.cast(pl.String).map_batches(digests, return_dtype=pl.String)
