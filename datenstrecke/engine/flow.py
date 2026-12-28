"""The files of a project: a flow file, and the manifest `datenstrecke.yaml`."""

from collections.abc import Iterable
from datetime import date, datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BeforeValidator, Field, StringConstraints, model_validator

from datenstrecke.engine.dataset import Dataset
from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.names import Name
from datenstrecke.engine.note import Note
from datenstrecke.engine.notify import Notify
from datenstrecke.engine.review import Review
from datenstrecke.engine.transforms import BaseTransform
from datenstrecke.engine.trigger import Trigger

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


def rules_read(value: Any) -> Any:
    """A project with one rule may write it without a list."""
    return [value] if isinstance(value, dict) else value or []


class Manifest(BaseSpec):
    """`datenstrecke.yaml`"""

    version: Literal[2]
    project: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]*$")]
    description: str = ""
    review: Review | None = Field(default=None, exclude_if=unset, description="What takes a second person")
    params: dict[Name, Param] = {}
    environments: dict[Literal["prod", "dev"], Overrides] = {}
    triggers: dict[Name, Trigger] = {}
    notify: Annotated[list[Notify], BeforeValidator(rules_read, json_schema_input_type=Notify | list[Notify])] = Field(
        default=[], description="Rules that say which events go to which channels"
    )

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
