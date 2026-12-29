from typing import Literal

import polars as pl

START = r"^\s*(?:(?:[A-Za-z][A-Za-z0-9+.-]*:)?//)?(?:[^/?#@\s]*@)?"
"""What can stand in front of the host: the scheme, and a name with a password."""
PATTERNS = {
    "scheme": r"^\s*([A-Za-z][A-Za-z0-9+.-]*)://",
    "host": START + r"(\[[^\]\s]*\]|[^/?#:\s]+)(?::\d*)?(?:[/?#]|\s*$)",
    "port": START + r"(?:\[[^\]\s]*\]|[^/?#:\s]+):(\d+)",
    "path": START + r"[^/?#\s]*(/[^?#\s]*)",
    "query": r"^[^?#]*\?([^#\s]+)",
    "fragment": r"#(\S+)",
}


def url_part(url: pl.Expr, part: Literal["scheme", "host", "port", "path", "query", "fragment"]) -> pl.Expr:
    """One part of a web address, such as the host. A part that is not there is null."""
    found = url.str.extract(PATTERNS[part])
    match part:
        case "scheme" | "host":
            # Capitals make no difference here.
            return found.str.to_lowercase()
        case "port":
            return found.cast(pl.Int64, strict=False)
        case _:
            return found
