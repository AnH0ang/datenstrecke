from typing import Any


class ApplicationError(Exception):
    """A rule of the domain was broken. Services raise it and the API answers 400.

    The message is in English, because logs and what is stored are for everybody. It is made of a text with places for
    `values`, so that the API can say the same in the language of whoever asks.
    """

    def __init__(
        self,
        text: str,
        code: str = "invalid",
        extra: list[dict[str, Any]] | None = None,
        values: dict[str, Any] | None = None,
    ) -> None:
        self.text = text
        self.values = values or {}
        self.message = text.format(**self.values) if self.values else text
        super().__init__(self.message)
        self.code = code
        self.extra = extra or []
        """Further errors of the same request, each with `detail`, `code` and `attr`."""


class NotFoundError(ApplicationError):
    """What was asked for does not exist. The API answers 404."""

    def __init__(self, text: str = "Not found.", values: dict[str, Any] | None = None) -> None:
        super().__init__(text, code="not_found", values=values)


class DefinitionError(Exception):
    """A project definition is wrong. The message is written for the person who edits it."""

    def __init__(self, message: str, field: str = "", code: str = "invalid") -> None:
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code


class StepError(Exception):
    """A step failed while it ran."""
