"""Who hears about what happens in `prod`."""

from typing import Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec

type Event = Literal[
    "run_failed",
    "run_recovered",
    "run_succeeded",
    "run_slow",
    "check_failed",
    "check_warned",
    "approval_waiting",
    "trigger_missed",
]


class Notify(BaseSpec):
    """These events go to these channels."""

    when: list[Event]
    to: list[str] = Field(description="Names of channels, which are configured on the server")
