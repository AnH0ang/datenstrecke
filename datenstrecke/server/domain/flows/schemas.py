from datetime import date
from typing import Annotated, Any, Literal

import msgspec
from msgspec import Meta

from datenstrecke.server.db.models.run import Action
from datenstrecke.server.domain.projects.schemas import Role
from datenstrecke.server.lib.schema import Input, Output, Text

Overrides = Annotated[dict[str, str], Meta(description="Unsaved text of flows and of the manifest, by path")]
Columns = Annotated[dict[str, str], Meta(description="Column to type")]
Rows = Annotated[int, Meta(ge=1, le=10_000)]


class GraphNode(Output):
    node: str
    role: Role
    flow: str
    type: Annotated[str, Meta(description="Of the transform, or of what writes the dataset")]
    kind: Annotated[str, Meta(description="Of a dataset: table, model or evaluation")]
    description: str
    group: str | None
    needs: Annotated[list[str], Meta(description="What a transform reads, or the transform that writes a dataset")]
    columns: Annotated[dict[str, str], Meta(description="Descriptions of columns")]


class Diagnostic(Output):
    """A problem in the files."""

    severity: Literal["error", "warning"]
    message: str
    file: str
    node: str | None
    field: str
    line: int
    code: str


class Graph(Output):
    nodes: list[GraphNode]
    diagnostics: list[Diagnostic]


class CheckInput(Input):
    overrides: Overrides = {}


class StepState(Output):
    """What a build would do with a step, and why."""

    type: str
    outputs: list[str]
    action: Action
    reason: str
    fingerprint: str
    settled: bool


class Check(Output):
    """What is known about the files as they are being edited."""

    diagnostics: list[Diagnostic]
    schemas: Annotated[dict[str, Columns], Meta(description="Dataset, then column to type")]
    ops: Annotated[
        dict[str, list[Columns]],
        Meta(description="Schemas before the first op and after each op of a query transform"),
    ]
    steps: Annotated[dict[str, StepState], Meta(description="By transform, or by dataset for one that is read")]


class PlanInput(Input):
    targets: list[str] = []
    force: bool = False
    params: dict[str, Any] = {}
    run_date: date | None = None


class PlanStep(Output):
    node: Annotated[str, Meta(description="A transform, or a dataset that is read from its connection")]
    type: str
    outputs: Annotated[list[str], Meta(description="The datasets of the step")]
    action: Action
    reason: str
    fingerprint: str
    needs: list[str]
    settled: bool
    pool: str
    usual_duration: Annotated[float | None, Meta(description="Seconds that its last build took")] = None


class Plan(Output):
    environment: str
    run_date: date
    params: dict[str, Any]
    targets: list[str]
    steps: list[PlanStep]


class Sample(msgspec.Struct):
    """Which rows of the inputs to read."""

    kind: Literal["first", "last", "random", "key", "filter"]
    by: Annotated[str, Meta(description="The column of key, or the condition of filter")] = ""


class BaseLook(Input):
    """A question to the engine about a dataset or a transform, for the files as they are being edited."""

    def request(self) -> dict[str, Any]:
        """What the engine wants to know."""
        values = msgspec.to_builtins(self)
        del values["overrides"], values["params"]
        return {name: value for name, value in values.items() if value is not None}


class PreviewInput(BaseLook):
    node: Annotated[str, Meta(min_length=1, description="A dataset or a transform")]
    overrides: Overrides = {}
    output: Annotated[str, Meta(description="For a transform: the output port")] = ""
    ops: Annotated[int, Meta(ge=0)] | None = None
    rows: Rows = 1000
    limit: Annotated[int, Meta(ge=1, le=10_000_000)] = 100_000
    sample: Annotated[Sample | None, Meta(description="The first rows when omitted")] = None
    column: Annotated[
        str,
        Meta(description="Answers with the most frequent values of this column, as `value` and `count`, not with rows"),
    ] = ""
    violations: Annotated[int, Meta(ge=0, description="The index of a check whose failing rows are wanted")] | None = (
        None
    )
    params: dict[str, Any] = {}


class ProfileInput(BaseLook):
    node: Annotated[str, Meta(min_length=1, description="A dataset or a transform")]
    overrides: Overrides = {}
    output: Annotated[str, Meta(description="For a transform: the output port")] = ""
    ops: Annotated[int, Meta(ge=0)] | None = None
    limit: Annotated[int, Meta(ge=1, le=10_000_000)] = 100_000
    sample: Annotated[Sample | None, Meta(description="The first rows when omitted")] = None
    params: dict[str, Any] = {}


class Bar(Output):
    """A part of a histogram."""

    label: str
    count: int


class Suggestion(Output):
    title: str
    reason: Annotated[str, Meta(description="What was found in the column")]
    op: Annotated[dict[str, Any], Meta(description="An entry for the ops of a query transform")]


class ProfileColumn(Output):
    name: str
    type: str
    nulls: int
    distinct: int | None
    min: Any
    max: Any
    mean: float | None
    histogram: list[Bar]
    suggestions: list[Suggestion]


class Profile(Output):
    rows: Annotated[int, Meta(description="How many rows were looked at")]
    columns: list[ProfileColumn]


class CodeInput(Input):
    node: Text
    overrides: Overrides = {}


class Code(Output):
    code: str


class StepParam(Output):
    name: str
    type: str
    required: bool
    default: Any


class StepFunction(Output):
    """A Python function that a transform can run."""

    function: str
    file: str
    line: int
    description: str
    inputs: Annotated[dict[str, str], Meta(description="Argument to what it takes")]
    params: list[StepParam]
    ports: Annotated[dict[str, str], Meta(description="Output port to the kind it gives")]
    trains: Annotated[
        bool, Meta(description="Whether it fits an estimator for a train_python transform, and is no python step")
    ]
    measures: Annotated[
        bool, Meta(description="Whether it measures a model, as the metric of a transform, and is no python step")
    ]


class StepList(Output):
    steps: list[StepFunction]


class FlowTest(Output):
    file: str
    name: str
    transform: str
    passed: bool
    message: str


class FlowTestList(Output):
    tests: list[FlowTest]
