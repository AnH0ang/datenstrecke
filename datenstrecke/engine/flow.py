from datetime import date, datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from datenstrecke.engine.data import Data, Name
from datenstrecke.engine.family import Strict
from datenstrecke.engine.transforms import Transform

CRON = r"^\s*(\S+\s+){4}\S+\s*$"
PARSERS: dict[str, type] = {"string": str, "int": int, "float": float, "bool": bool}


def timezone_check(name: str) -> str:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError(f"Unknown time zone {name}") from error
    return name


VERSION = 2


class Flow(Strict):
    """One flow file. A data node needs an entry only for what it does not get from a transform."""

    description: str = ""
    data: dict[Name, Data] = {}
    transforms: dict[Name, Transform] = {}


class Param(Strict):
    type: Literal["string", "int", "float", "bool", "date", "datetime"]
    default: str | bool | int | float | date | datetime
    description: str = ""

    @model_validator(mode="after")
    def default_fits(self) -> "Param":
        self.parse(self.default)
        return self

    def parse(self, value: Any) -> Any:
        """A value given in YAML, on the command line or in a request, as the type of the parameter."""
        try:
            if self.type == "date":
                return value if type(value) is date else date.fromisoformat(str(value)[:10])
            if self.type == "datetime":
                return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
            if self.type == "bool":
                return {"true": True, "false": False}[str(value).lower()]
            return PARSERS[self.type](value)
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"{value!r} is not a {self.type}") from error


class Overrides(Strict):
    params: dict[Name, Any] = {}


class Trigger(Strict):
    cron: Annotated[str, StringConstraints(pattern=CRON)] = Field(description="Five fields, such as 0 5 * * 1")
    timezone: Annotated[str, AfterValidator(timezone_check)] = "UTC"
    build: Annotated[list[Name], Field(min_length=1, description="The data nodes to build")]
    params: dict[Name, Any] = {}


class Notify(Strict):
    when: list[Literal["run_failed", "run_succeeded", "check_failed", "approval_waiting"]]
    to: list[str] = Field(description="Names of channels, which are configured on the server")


class Manifest(Strict):
    """`datenstrecke.yaml`"""

    version: Literal[2]
    project: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]*$")]
    description: str = ""
    params: dict[Name, Param] = {}
    environments: dict[Literal["prod", "dev"], Overrides] = {}
    triggers: dict[Name, Trigger] = {}
    notify: Notify | None = None

    def values(self, environment: str, given: dict[str, Any]) -> dict[str, Any]:
        """Parameter values for a run: defaults, then the environment, then what the caller gives."""
        kind = "prod" if environment == "prod" else "dev"
        overrides = self.environments[kind].params if kind in self.environments else {}
        unknown = set(given) - set(self.params)
        if unknown:
            raise ValueError(f"Unknown parameter {', '.join(sorted(unknown))}")
        merged = {**{name: param.default for name, param in self.params.items()}, **overrides, **given}
        return {name: self.params[name].parse(value) for name, value in merged.items() if name in self.params}
