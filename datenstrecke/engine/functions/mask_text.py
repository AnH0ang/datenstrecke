import polars as pl


def mask_text(column: pl.Expr, first: int = 0, last: int = 0, character: str = "*") -> pl.Expr:
    """Hide the characters of a text, except for some at its start and its end."""
    text, shown = column.cast(pl.String).str, first + last
    hidden = {"pattern": "(?s).", "value": character.replace("$", "$$")}
    middle = text.slice(first, text.len_chars() - shown).str.replace_all(**hidden)
    parts = text.head(first) + middle + text.tail(last)
    # A text that is no longer than what may be read would be shown as a whole.
    return pl.when(text.len_chars() > shown).then(parts).otherwise(text.replace_all(**hidden))
