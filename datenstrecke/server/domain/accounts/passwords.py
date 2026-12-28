import gzip
from functools import cache
from pathlib import Path

from datenstrecke.server.lib.exceptions import ApplicationError

SHORTEST = 8


@cache
def common_passwords() -> frozenset[str]:
    """The 20,000 passwords that are used the most: the list of Royce Williams, as Django ships it."""
    packed = Path(__file__).with_name("common-passwords.txt.gz").read_bytes()
    return frozenset(gzip.decompress(packed).decode().split())


def password_check(password: str) -> None:
    if len(password) < SHORTEST:
        raise ApplicationError(
            f"This password is too short. It must contain at least {SHORTEST} characters.",
            code="password_too_short",
            attr="password",
        )
    if password.lower().strip() in common_passwords():
        raise ApplicationError("This password is too common.", code="password_too_common", attr="password")
