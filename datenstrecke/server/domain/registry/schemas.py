from datetime import datetime
from typing import Annotated, Any

from msgspec import Meta

from datenstrecke.server.domain.runs.schemas import CheckResult, Snapshot
from datenstrecke.server.lib.schema import Input, Output, Text

Metrics = dict[str, float]
LongText = Annotated[str, Meta(max_length=10_000)]
Values = dict[str, Any]
Threshold = Annotated[float, Meta(ge=0.001, le=0.999)] | None


class ModelCard(Output):
    """What people wrote about a model."""

    purpose: str
    limitations: str
    contact: str
    editor: str
    updated_at: datetime | None


class ModelCardInput(Input):
    purpose: LongText
    limitations: LongText
    contact: Annotated[str, Meta(max_length=200)]


class Markdown(Output):
    markdown: str


class ModelNote(Output):
    """What people wrote about one version."""

    text: str
    tags: list[str]
    editor: str
    updated_at: datetime


class ModelNoteInput(Input):
    text: LongText
    tags: Annotated[list[Annotated[str, Meta(max_length=40)]], Meta(max_length=20)]


class ModelInput(Output):
    """What a form needs to know about a feature."""

    name: str
    type: str
    typical: Annotated[Any, Meta(description="The median or the usual text")] = None
    min: float | None = None
    max: float | None = None
    choices: list[str] = []


class LearningPoint(Output):
    """The metrics after a part of the rows, when a learning curve was asked for."""

    rows: int
    learned: Metrics
    measured: Metrics


class ModelWarning(Output):
    code: str
    message: str


class Evaluation(Output):
    """One measurement of a version. Its report is large, so it is read on its own."""

    node: str
    fingerprint: str
    built_at: datetime
    metrics: Metrics
    minimized: Annotated[list[str], Meta(description="The metrics of which less is better")]


class Version(Output):
    """One version of a model."""

    version: str
    run_id: str
    task: str
    target: str
    features: list[str]
    inputs: Annotated[list[ModelInput], Meta(description="What a form needs to know about each feature")]
    classes: Annotated[list[str], Meta(description="Empty for a regression")]
    params: dict[str, Any]
    trained_on: str
    metrics: Metrics
    importance: Annotated[list[list[Any]], Meta(description="Pairs of a feature and its weight")]
    estimators: Annotated[list[str], Meta(description="Import paths. Several for an ensemble")]
    minimized: Annotated[list[str], Meta(description="The metrics of which less is better")]
    learning: list[LearningPoint]
    trees: Annotated[int, Meta(description="How many trees the model has")]
    warnings: list[ModelWarning]
    note: str
    tags: list[str]
    lock: str
    snapshot: Snapshot
    environments: list[str]
    checks: list[CheckResult]
    evaluations: list[Evaluation]


class Model(Output):
    """A model with its versions, newest first."""

    node: str
    card: ModelCard
    versions: list[Version]


class PointerInput(Input):
    fingerprint: Text


class PointerMoved(Output):
    environment: str
    fingerprint: str


class EvaluationReport(Output):
    """The curves, tables and explanations of one evaluation."""

    node: str
    fingerprint: str
    built_at: datetime
    metrics: Metrics
    report: dict[str, Any] | None


class Member(Output):
    """A part of a candidate, which is an ensemble when it has several."""

    name: str
    estimator: str
    params: dict[str, Any]


class Candidate(Output):
    """Something that was tried for a version."""

    name: str
    ensemble: str | None
    members: list[Member]
    metrics: Metrics
    folds: list[Metrics]
    trials: int
    seconds: float


class Trial(Output):
    candidate: str
    params: dict[str, Any]
    value: float


class ClassScore(Output):
    """How well a class is found."""

    label: str
    precision: float
    recall: float
    f1: float
    rows: int


class Training(Output):
    """How a version came about: what it was chosen from, and how it did on each part of the rows."""

    metric: Annotated[str, Meta(description="The one that decided")]
    minimize: Annotated[bool, Meta(description="Whether less of it is better")]
    folds: Annotated[list[Metrics], Meta(description="The metrics on each part that was held out")]
    leaderboard: Annotated[list[Candidate], Meta(description="The candidates, the best one first")]
    trials: Annotated[list[Trial], Meta(description="What the search tried, in its order")]
    classes: list[ClassScore]


class NotebookText(Output):
    code: str


class TrainingNotebookInput(Input):
    branch: Text
    name: Annotated[str, Meta(max_length=64, pattern=r"^[a-z][a-z0-9_]*$")]
    fingerprint: Text


class NotebookPath(Output):
    path: str


class ScoreInput(Input):
    row: Annotated[Values, Meta(description="A value for each feature. A missing one is empty")]
    threshold: Threshold = None


class ScoreOutput(Output):
    outcome: Annotated[str, Meta(description="The class. Empty for a regression")]
    value: Annotated[float, Meta(description="Its probability, or the predicted value")]
    usual: Annotated[float | None, Meta(description="The average over the training data")] = None


class Reason(Output):
    """How much a feature moved a prediction."""

    feature: str
    value: str | None
    effect: float


class Score(Output):
    """What a version says about a row, and why."""

    prediction: Any
    outputs: list[ScoreOutput]
    reasons: list[Reason]


class CounterfactualInput(Input):
    row: Values
    threshold: Threshold = None
    outcome: Annotated[str | None, Meta(description="The class that is wanted")] = None
    min: Annotated[float | None, Meta(description="Of a regression: the smallest value")] = None
    max: Annotated[float | None, Meta(description="Of a regression: the largest value")] = None
    fixed: Annotated[list[str], Meta(description="Features that cannot be changed")] = []


class FeatureChange(Output):
    feature: str
    before: Any
    after: Any


class Counterfactual(Output):
    """A changed row for which a version says something else."""

    changes: list[FeatureChange]
    outcome: str
    value: float


class CounterfactualList(Output):
    already: Annotated[bool, Meta(description="The row has the wanted result as it is")]
    found: list[Counterfactual]


class TreeNode(Output):
    parent: Annotated[int | None, Meta(description="Its place in this list")]
    rule: str
    rows: int | None
    value: float | None
    label: str
    leaf: bool


class Tree(Output):
    number: int
    unit: Annotated[str, Meta(description="What the values are: a share, a value or a score")]
    nodes: list[TreeNode]


class TreeAnswer(Output):
    total: Annotated[int, Meta(description="How many trees the model has")]
    tree: Tree | None


class EvaluationRowsInput(Input):
    actual: Annotated[str | None, Meta(description="The true class. Empty is any")] = None
    predicted: Annotated[str | None, Meta(description="The predicted class. Empty is any")] = None
    threshold: Threshold = None
    limit: Annotated[int, Meta(ge=1, le=200)] = 50


class RowColumn(Output):
    name: str
    type: str


class PredictedRow(Output):
    values: Values
    actual: Any
    predicted: Any
    outputs: Annotated[list[float], Meta(description="One for each outcome")]
    reasons: list[Reason]


class EvaluationRows(Output):
    """Rows of an evaluation, with what the model said about them."""

    total: int
    columns: list[RowColumn]
    target: Annotated[str, Meta(description="The column that the model predicts")]
    features: list[str]
    outcomes: list[str]
    rows: list[PredictedRow]
