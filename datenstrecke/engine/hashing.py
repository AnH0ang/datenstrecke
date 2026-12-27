import hashlib


def digest(text: str, size: int = 8) -> str:
    """A short hash that is the same in every process and on every machine."""
    return hashlib.blake2b(text.encode(), digest_size=size).hexdigest()
