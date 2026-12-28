"""One build in the history of a dataset, with what the charts over time show of it."""

from collections.abc import Iterable
from datetime import datetime
from typing import TYPE_CHECKING, Self

from datenstrecke.engine.checks import CheckResult
from datenstrecke.engine.drift import ColumnDrift
from datenstrecke.engine.history import Build

if TYPE_CHECKING:
    from datenstrecke.engine.store import Manifest

SAID = ("prediction", "probability", "score")
"""How the names of the columns start that a prediction adds."""


class Record(Build):
    """The checks read only the numbers of `Build`. A build from before the rest was kept has nothing in it."""

    fingerprint: str
    built_at: datetime
    stopped: bool = False
    """A check failed, so the build did not become current, and the checks do not learn from it."""
    versions: dict[str, str] = {}
    """The versions of the models that it was made with, by the dataset of the model."""
    metrics: dict[str, float] = {}
    minimized: list[str] = []
    """The metrics of which less is better."""
    judged: int | None = None
    """Of an evaluation: how many rows measured the model."""
    checks: list[CheckResult] = []
    """The results with a value, and the ones that did not pass."""

    @classmethod
    def measured(
        cls,
        manifest: "Manifest",
        results: Iterable[CheckResult] = (),
        versions: dict[str, str] | None = None,
        *,
        stopped: bool = False,
    ) -> Self:
        rows, columns = (manifest.output.rows, manifest.output.columns) if manifest.output else (0, [])
        return cls(
            **Build.of(rows, columns).model_dump(),
            fingerprint=manifest.fingerprint,
            built_at=manifest.created_at,
            stopped=stopped,
            versions=versions or {},
            metrics=manifest.metrics,
            minimized=manifest.report.minimized if manifest.report else [],
            judged=manifest.report.rows if manifest.report else None,
            checks=[result for result in results if result.value is not None or result.status != "passed"],
        )

    @property
    def status(self) -> str:
        """`passed`, `warned` or `failed`."""
        if self.stopped:
            return "failed"
        return "warned" if any(item.status == "failed" for item in self.checks) else "passed"

    @property
    def averages(self) -> dict[str, float]:
        """The mean of each column that a prediction added."""
        said = {name: numbers for name, numbers in self.columns.items() if name.startswith(SAID)}
        return {name: numbers["mean"] for name, numbers in said.items() if "mean" in numbers}

    def drift(self, model: str) -> list[ColumnDrift]:
        """How far each column was from the rows that a model learned from."""
        own = [result for result in self.checks if result.type == "drift" and result.about == model]
        # Two checks can look at the same column. The last one counts.
        return list({column.name: column for result in own for column in result.columns}.values())
