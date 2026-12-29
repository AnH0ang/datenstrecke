from typing import Any


class ApplicationError(Exception):
    """A rule of the domain was broken. Services raise it and the API answers 400."""

    def __init__(self, message: str, code: str = "invalid", extra: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.extra = extra or []
        """Further errors of the same request, each with `detail`, `code` and `attr`."""


class NotFoundError(ApplicationError):
    """What was asked for does not exist. The API answers 404."""

    def __init__(self, message: str = "Not found.") -> None:
        super().__init__(message, code="not_found")


class DefinitionError(Exception):
    """A project definition is wrong. The message is written for the person who edits it."""

    def __init__(self, message: str, field: str = "", code: str = "invalid") -> None:
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code


class StepError(Exception):
    """A step failed while it ran."""
