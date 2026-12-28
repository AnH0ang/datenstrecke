"""The files of a project: a flow file, and the manifest `datenstrecke.yaml`."""

from collections.abc import Iterable
from datetime import date, datetime
from typing import Annotated, Any, Literal, Self
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, model_validator

from datenstrecke.engine.dataset import Dataset
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.names import Name
from datenstrecke.engine.note import Note
from datenstrecke.engine.transforms import BaseTransform

MANIFEST = "datenstrecke.yaml"


def flow_files(files: Iterable[str]) -> list[str]:
    return sorted(path for path in files if path.startswith("flows/") and path.endswith((".yaml", ".yml")))


class Flow(BaseSpec):
    """One flow file. A dataset needs an entry only for what it does not get from a transform."""

    description: str = ""
    datasets: dict[Name, Annotated[Dataset, BeforeValidator(lambda value: value or {})]] = {}
    transforms: dict[Name, BaseTransform] = {}
    notes: dict[Name, Note] = Field(default={}, description="Remarks that stand on the canvas")


class Param(BaseSpec):
    type: Literal["string", "int", "float", "bool", "date", "datetime"]
    default: str | bool | int | float | date | datetime
    description: str = ""

    @model_validator(mode="after")
    def default_fits(self) -> Self:
        self.parse(self.default)
        return self

    def parse(self, value: Any) -> Any:
        """A value given in YAML, on the command line or in a request, as the type of the parameter."""
        try:
            match self.type:
                case "string":
                    return str(value)
                case "int":
                    return int(value)
                case "float":
                    return float(value)
                case "bool":
                    return {"true": True, "false": False}[str(value).lower()]
                case "date":
                    return date.fromisoformat(str(value)[:10])
                case "datetime":
                    return datetime.fromisoformat(str(value))
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"{value!r} is not a {self.type}") from error


class Overrides(BaseSpec):
    params: dict[Name, Any] = {}


def timezone_check(name: str) -> str:
    try:
        ZoneInfo(name)
    except (KeyError, ValueError) as error:
        raise ValueError(f"Unknown time zone {name}") from error
    return name


class Trigger(BaseSpec):
    cron: Annotated[str, StringConstraints(pattern=r"^\s*(\S+\s+){4}\S+\s*$")] = Field(
        description="Five fields, such as 0 5 * * 1"
    )
    timezone: Annotated[str, AfterValidator(timezone_check)] = "UTC"
    build: Annotated[list[Name], Field(min_length=1, description="The datasets to build")]
    params: dict[Name, Any] = {}


class Notify(BaseSpec):
    when: list[Literal["run_failed", "run_succeeded", "check_failed", "check_warned", "approval_waiting"]]
    to: list[str] = Field(description="Names of channels, which are configured on the server")


class Manifest(BaseSpec):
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
        unknown = given.keys() - self.params.keys()
        if unknown:
            raise ValueError(f"Unknown parameter {', '.join(sorted(unknown))}")
        overrides = self.environments.get("prod" if environment == "prod" else "dev", Overrides()).params
        return {
            name: param.parse(given.get(name, overrides.get(name, param.default)))
            for name, param in self.params.items()
        }
