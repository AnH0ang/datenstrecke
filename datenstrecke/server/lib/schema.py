"""What the shapes of requests and answers are made of."""

from typing import Annotated, Any, ClassVar, Self

import msgspec
from msgspec import Meta

Text = Annotated[str, Meta(min_length=1, pattern=r"\S")]
"""Something that somebody has to write."""
Slug = Annotated[str, Meta(max_length=64, pattern=r"^[-a-zA-Z0-9_]+$")]
Email = Annotated[str, Meta(max_length=150, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s.]+\s*$")]


class Output(msgspec.Struct):
    """An answer, or a part of one."""

    @classmethod
    def of(cls, source: Any, **values: Any) -> Self:
        """Read the fields from an object. `values` replace some of them."""
        if not values:
            return msgspec.convert(source, cls, from_attributes=True)
        found = {
            encoded: values[name] if name in values else getattr(source, name)
            for name, encoded in zip(cls.__struct_fields__, cls.__struct_encode_fields__, strict=True)
        }
        return msgspec.convert(found, cls, from_attributes=True)


class Input(msgspec.Struct):
    """The body of a request. Spaces around a text are a slip, so they are cut off."""

    verbatim: ClassVar[frozenset[str]] = frozenset()
    """The fields where a space means something."""

    def __post_init__(self) -> None:
        for name in self.__struct_fields__:
            value = getattr(self, name)
            if type(value) is str and name not in self.verbatim:
                setattr(self, name, value.strip())


class Deleted(Output):
    deleted: bool = True


class ErrorDetail(Output):
    """One thing that is wrong."""

    code: Annotated[str, Meta(description="Stable, for a program to act on")]
    detail: Annotated[str, Meta(description="A sentence for a person")]
    attr: Annotated[str | None, Meta(description="The field of the request that it is about")] = None


class ErrorAnswer(Output):
    """The one shape of every failure."""

    type: Annotated[str, Meta(description="`validation_error`, `client_error` or `server_error`")]
    errors: list[ErrorDetail]
