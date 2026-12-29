"""What the engine sends, as Python sees it. The engine has checked it, so these say only what the code here needs."""

from abc import ABC
from collections.abc import Iterable
from importlib import import_module
from inspect import isabstract
from pkgutil import iter_modules
from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict


class BaseSpec(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class BaseTyped(BaseSpec, ABC):
    """One kind among several, selected by the field `type`. Every concrete class below a family registers itself."""

    registry: ClassVar[dict[str, Any]]

    type: str

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        if (
            hasattr(cls, "registry")
            and "registry" not in vars(cls)
            and not isabstract(cls)
            and ABC not in cls.__bases__
        ):
            cls.registry[cls.model_fields["type"].default] = cls

    @classmethod
    def parse(cls, value: dict[str, Any]) -> Self:
        return cls.registry[value["type"]].model_validate(value)


def members_load(package: str, path: Iterable[str]) -> None:
    """Import every module of a package, so that a new member is a new file and nothing else."""
    for module in iter_modules(path):
        import_module(f"{package}.{module.name}")
