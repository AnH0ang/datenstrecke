"""Services repeat what they were sent, in their answers and in the addresses that they lead to."""

import re
from collections.abc import Iterable
from functools import lru_cache
from html import escape

MARK = "•••"
IN_ADDRESS = "***"
"""The same for an address, which would spell the other one in nine escapes."""


def blanked(text: str, secrets: Iterable[str], mark: str = MARK) -> str:
    """A text without the secrets in it, however an address, a form, JSON or HTML spells them."""
    # A secret can be a part of another one.
    for secret in sorted({secret for secret in secrets if secret}, key=len, reverse=True):
        text = spellings(secret).sub(mark, text)
    return text


@lru_cache(maxsize=256)
def spellings(secret: str) -> re.Pattern[str]:
    return re.compile("".join(map(spellings_of, secret)))


def spellings_of(character: str) -> str:
    """One character as it is, or escaped. An escape can be in upper or lower case, and escaped once more."""
    if character.isascii() and character.isalnum():
        return character
    once = "".join(f"%(?:25)*{byte:02x}" for byte in character.encode())
    plain, code = re.escape(character), ord(character)
    ways = [rf"\\?{plain}", once, rf"\\u{code:04x}", f"&#0*{code};", f"&#x0*{code:x};", re.escape(escape(character))]
    return f"(?i:{'|'.join([*ways, *([r'\+'] if character == ' ' else [])])})"
