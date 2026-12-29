"""Paths stay below the address of a connection, however a server reads them."""

import re
from urllib.parse import unquote


def leaves(path: str) -> bool:
    """Whether a path leads out of its folder for any server: for one that decodes `%2e%2e` once more, for one that
    takes a backslash for a slash, and for one that ignores what comes after a semicolon."""
    for _ in range(10):
        if (decoded := unquote(path)) == path:
            break
        path = decoded
    else:
        # Nobody writes a name like that.
        return True
    return "\0" in path or any(part.partition(";")[0] == ".." for part in re.split(r"[/\\]", path))
