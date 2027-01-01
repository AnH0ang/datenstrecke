"""What the server asks the runtime: names, places and settings, and never data or secrets."""

import json
import os
from collections.abc import Mapping
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel

from datenstrecke.connections.types.place import Place
from datenstrecke.connections.types.shared import SharedSnapshot
from datenstrecke.explorations.types import BaseExploration
from datenstrecke.explorations.types.choice import Choice
from datenstrecke.flows.sample import Sample
from datenstrecke.learning.tracking import Tracker
from datenstrecke.runs.plan import Plan
from datenstrecke.snapshots.store import Store

PAYLOAD = "DATENSTRECKE_PAYLOAD"
SECRETS = "DATENSTRECKE_SECRETS_"


class PreviewRequest(BaseModel):
    node: str
    """A dataset, for its rows, or a transform, for what it would write."""
    output: str = ""
    """For a transform: the output port. Empty is the first one."""
    ops: int | None = None
    """For a query transform: how many ops to apply. None applies all."""
    rows: int = 1_000
    limit: int = 100_000
    """How many rows to read of each input."""
    sample: Sample = Sample()
    column: str = ""
    """A column whose most frequent values are wanted in the place of the rows."""
    violations: int | None = None
    """The index of a check whose failing rows are wanted."""


class Payload(BaseModel):
    task: Literal[
        "node",
        "plan",
        "inspect",
        "preview",
        "profile",
        "explore",
        "ask",
        "browse",
        "look",
        "test",
        "watch",
        "session",
        "report",
        "draft",
    ]
    project: str
    folder: str = ""
    """Where the project is in the store. Without it, that is its name."""
    checkout: str
    store: str
    environment: str
    run_date: date
    params: dict[str, Any] = {}
    connections: dict[str, dict[str, Any]] = {}
    shared: dict[str, SharedSnapshot] = {}
    """The datasets of other projects that this one reads, as far as those share them with it."""
    current: dict[str, str] = {}
    overrides: dict[str, str] = {}
    """Unsaved text of YAML files, and of the fixtures of flow tests, by path."""
    tracking_uri: str = ""
    workspace: str = ""
    commit: str = ""
    targets: list[str] = []
    force: bool = False
    plan: Plan | None = None
    node: str = ""
    preview: PreviewRequest | None = None
    exploration: BaseExploration | None = None
    question: dict[str, Any] = {}
    """What is asked about a version of a model. The runtime knows the questions."""
    report: str = ""
    """The name of the report whose numbers are wanted."""
    choices: list[Choice] = []
    """What a reader has chosen in the filters of the report."""
    items: list[dict[str, Any]] = []
    """Items of a report that are not saved yet, as they would stand in its file."""
    connection: str = ""
    prefix: str = ""
    place: Place | None = None
    """Where the file is that is looked at."""
    trigger: str = ""
    """The trigger whose data is looked at."""
    result: str
    """Where the runtime writes its answer as JSON."""
    frame: str = ""
    """Where a preview or an exploration writes its rows as an Arrow stream."""

    def store_open(self) -> Store:
        return Store(self.store, self.folder or self.project)

    def tracker(self) -> Tracker:
        return Tracker(uri=self.tracking_uri, workspace=self.workspace or None)


def secrets_write(secrets: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """The secrets of each connection, by field, as environment variables.

    Each connection has a variable of its own. A name that joins it with the field would be the same for the password
    of `crm_ssh` and the SSH password of `crm`.
    """
    return {f"{SECRETS}{connection}": json.dumps(values) for connection, values in secrets.items()}


def secrets_read(connection: str) -> dict[str, str]:
    """The other side of `secrets_write`."""
    return json.loads(os.environ.get(f"{SECRETS}{connection}", "{}"))
