"""One way to extend the engine: families of specs whose members register themselves under their YAML tag.

A new op, check, transform or connection is one class. Its form in the Studio, its JSON Schema and its completion in
the editor follow from its fields. A package adds members through the entry points `datenstrecke.ops` and so on.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from functools import cache
from importlib import import_module
from inspect import isabstract
from pkgutil import iter_modules
from typing import Annotated, Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, GetCoreSchemaHandler, TypeAdapter
from pydantic_core import CoreSchema, core_schema


class BaseSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def unset(value: Any) -> bool:
    """For `exclude_if` of a field that came later. Without it, a new field would change every fingerprint."""
    return value in (None, "", [], {})


class BaseFamily(BaseSpec, ABC):
    """The class that holds a registry is the family. Every concrete class below it is a member."""

    registry: ClassVar[dict[str, Any]]

    @classmethod
    @abstractmethod
    def tag(cls) -> str:
        """What selects this member in YAML."""

    @classmethod
    @abstractmethod
    def tag_of(cls, value: Any) -> str | None:
        """The tag of a raw YAML value or of a parsed member."""

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        # A class that names ABC is only there to derive from, also when it leaves nothing open.
        derived = isabstract(cls) or ABC in cls.__bases__
        if hasattr(cls, "registry") and "registry" not in vars(cls) and not derived:
            cls.registry[cls.tag()] = cls

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: GetCoreSchemaHandler) -> CoreSchema:
        if "registry" not in vars(cls) or not cls.registry:
            return handler(source)
        members = {tag: handler.generate_schema(member) for tag, member in cls.registry.items()}
        return core_schema.tagged_union_schema(members, discriminator=cls.tag_of)

    @classmethod
    @cache
    def adapter(cls) -> TypeAdapter[Any]:
        """Validates one member of the family."""
        # Pydantic keeps the schema that the bare class had before its members existed, but not of an annotated one.
        return TypeAdapter(Annotated[cls, "member"])

    @classmethod
    def parse(cls, value: Any) -> Self:
        return cls.adapter().validate_python(value)


class BaseTyped(BaseFamily):
    """Selected by the field `type`, as in `{type: query, …}`."""

    type: str

    @classmethod
    def tag(cls) -> str:
        return cls.model_fields["type"].default

    @classmethod
    def tag_of(cls, value: Any) -> str | None:
        return value.get("type") if isinstance(value, dict) else getattr(value, "type", None)


class BaseKeyed(BaseFamily):
    """Selected by the key that only this member has, as in `{limit: 5}`."""

    shared: ClassVar[set[str]] = set()
    """The fields that a member can have beside the one that selects it."""

    @classmethod
    def tag(cls) -> str:
        return next(field.alias or name for name, field in cls.model_fields.items() if name not in cls.shared)

    @classmethod
    def tag_of(cls, value: Any) -> str | None:
        if isinstance(value, dict):
            return next((key for key in value if key not in cls.shared), None)
        return value.tag() if isinstance(value, cls) else None


def members_load(package: str, path: Iterable[str]) -> None:
    """Import every module of a package, so that a new member is a new file and nothing else.

    A folder in it is no member. Whatever needs one imports it, and the tests of the package stay unread.
    """
    for module in iter_modules(path):
        if not module.ispkg:
            import_module(f"{package}.{module.name}")
