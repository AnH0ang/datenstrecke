"""One extension mechanism: a family of spec classes that register themselves under their YAML tag."""

from abc import ABC, abstractmethod
from importlib.metadata import entry_points
from inspect import isabstract
from typing import Annotated, Any, ClassVar

from pydantic import BaseModel, ConfigDict, GetCoreSchemaHandler, TypeAdapter
from pydantic_core import CoreSchema, core_schema


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Family(Strict, ABC):
    """Base of a spec family. Members register themselves."""

    registry: ClassVar[dict[str, type["Family"]]]

    @classmethod
    @abstractmethod
    def tag(cls) -> str:
        """The key that selects this member in YAML."""

    @staticmethod
    @abstractmethod
    def tag_of(value: Any) -> str | None:
        """The tag of a raw YAML value or of a parsed member."""

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        # The class that holds the registry is the family, not one of its members.
        if not isabstract(cls) and "registry" not in vars(cls):
            cls.registry[cls.tag()] = cls

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: GetCoreSchemaHandler) -> CoreSchema:
        if "registry" not in vars(cls) or not cls.registry:
            return handler(source)
        members = {tag: handler.generate_schema(member) for tag, member in cls.registry.items()}
        return core_schema.tagged_union_schema(members, discriminator=cls.tag_of)


def plugins_load(group: str) -> None:
    """Import every package that declares members of a family."""
    for entry in entry_points(group=group):
        entry.load()


def member_adapter(family: type[Family]) -> TypeAdapter[Any]:
    """Validates one member of a family. Pydantic caches the schema of a bare class before its members exist."""
    return TypeAdapter(Annotated[family, "member"])
