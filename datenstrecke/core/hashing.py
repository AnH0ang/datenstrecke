import hashlib
import json
from typing import Any


def digest(text: str, size: int = 8) -> str:
    """A short hash that is the same in every process and on every machine."""
    return hashlib.blake2b(text.encode(), digest_size=size).hexdigest()


def short(value: Any) -> str:
    """The hash of a definition or of anything else that JSON holds."""
    return digest(json.dumps(value, sort_keys=True, default=str), size=6)
