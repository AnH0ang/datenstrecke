"""Passwords, the digests of secrets, and the encryption of what has to be read again."""

import base64
import hashlib
import secrets
from functools import cache
from hmac import compare_digest

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, MultiFernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from datenstrecke.server.settings import settings_get

HASHER = PasswordHasher()
UNUSABLE = "!"
"""How the hash of an account starts that has no password."""


def password_hash(password: str | None) -> str:
    return HASHER.hash(password) if password else UNUSABLE + secrets.token_urlsafe(30)


def password_verify(password: str, stored: str) -> bool:
    """Whether a password fits. Hashes from before the server left Django start with the name of their method."""
    if stored.startswith("pbkdf2_sha256$"):
        _, rounds, salt, digest = stored.split("$")
        found = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(rounds))
        return compare_digest(base64.b64encode(found).decode(), digest)
    try:
        return HASHER.verify(stored, password)
    except (InvalidHashError, VerifyMismatchError):
        return False


@cache
def decoy() -> str:
    """The hash of nobody's password. Trying one takes as long for an address that has no account."""
    return HASHER.hash(secrets.token_urlsafe(30))


def password_outdated(stored: str) -> bool:
    """Whether a hash should be made again, now that the password is known."""
    return not stored.startswith("$argon2") or HASHER.check_needs_rehash(stored)


def digest(secret: str) -> str:
    """What is stored of a secret that is long and random already."""
    return hashlib.sha256(secret.encode()).hexdigest()


@cache
def cipher_of(secret_key: str, salts: tuple[str, ...]) -> MultiFernet:
    """Deriving a key takes a tenth of a second, so it happens once."""
    keys = []
    for salt in salts:
        derived = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt.encode(), iterations=100_000)
        keys.append(Fernet(base64.urlsafe_b64encode(derived.derive(secret_key.encode()))))
    return MultiFernet(keys)


def cipher() -> MultiFernet:
    server = settings_get().server
    return cipher_of(server.secret_key, tuple(server.encryption_keys))
