"""What starts a build of `prod` without a person."""

from datetime import timedelta
from typing import Annotated, Any, Self
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from datenstrecke.core.durations import Duration, duration_parse
from datenstrecke.core.family import BaseSpec
from datenstrecke.core.names import Name


def timezone_check(name: str) -> str:
    try:
        ZoneInfo(name)
    except (KeyError, ValueError) as error:
        raise ValueError(f"Unknown time zone {name}") from error
    return name


def interval_check(text: str) -> str:
    if duration_parse(text) < timedelta(minutes=1):
        raise ValueError("Look once a minute at most, such as 1m")
    return text


class Watch(BaseSpec):
    """Data that a trigger looks at in an interval. It starts when the data is different from the last time."""

    datasets: list[Name] = Field(
        default=[], description="Files, tables of a lake or datasets of other projects that this one reads"
    )
    connection: str | None = Field(default=None, description="The database that the query runs in")
    query: str | None = Field(
        default=None, description="Its result is compared, such as SELECT MAX(updated_at) FROM orders"
    )
    every: Annotated[Duration, AfterValidator(interval_check)] = Field(
        default="10m", description="How often to look, such as 10m or 1h"
    )

    @model_validator(mode="after")
    def one_subject(self) -> Self:
        if self.datasets and (self.connection or self.query):
            raise ValueError("Give either datasets, or a connection and a query")
        if not self.datasets and not (self.connection and self.query):
            raise ValueError("Give datasets, or a connection and a query")
        return self


class Trigger(BaseSpec):
    """It starts by one of `cron`, `watch`, `after` and `webhook`."""

    cron: Annotated[str, StringConstraints(pattern=r"^\s*(\S+\s+){4}\S+\s*$")] | None = Field(
        default=None, description="Five fields, such as 0 5 * * 1"
    )
    watch: Watch | None = Field(default=None, description="Starts when data has changed")
    after: Name | None = Field(default=None, description="Starts when a run of this trigger has succeeded")
    webhook: bool = Field(default=False, description="Starts by a call to an address that is made on the server")
    timezone: Annotated[str, AfterValidator(timezone_check)] = Field(
        default="UTC", description="For the schedule, and for the date of the run"
    )
    build: Annotated[list[Name], Field(min_length=1, description="The datasets to build")]
    params: dict[Name, Any] = {}

    @model_validator(mode="after")
    def one_start(self) -> Self:
        if sum(map(bool, (self.cron, self.watch, self.after, self.webhook))) != 1:
            raise ValueError("Give one of cron, watch, after or webhook")
        return self
