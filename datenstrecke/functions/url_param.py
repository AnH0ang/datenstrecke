import re
from urllib.parse import unquote_plus

import polars as pl


def url_param(url: pl.Expr, name: str) -> pl.Expr:
    """The value of one parameter behind the question mark of a web address, with its signs decoded."""

    def decoded(values: pl.Series) -> pl.Series:
        texts = [None if value is None else unquote_plus(value) for value in values]
        return pl.Series(values.name, texts, dtype=pl.String)

    found = url.str.extract(rf"^[^?#]*\?(?:[^#]*&)?{re.escape(name)}=([^&#\s]*)")
    return found.map_batches(decoded, return_dtype=pl.String)
