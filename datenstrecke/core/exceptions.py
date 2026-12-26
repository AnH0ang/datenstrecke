from typing import Any


class ApplicationError(Exception):
    """A rule of the domain was broken. Services raise it and the API answers 400."""

    def __init__(self, message: str, code: str = "invalid", extra: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.extra = extra or []
        """Further errors of the same request, each with `detail`, `code` and `attr`."""
