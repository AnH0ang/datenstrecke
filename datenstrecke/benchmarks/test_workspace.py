"""What the Studio asks the engine while somebody edits a flow."""

from pytest_benchmark.fixture import BenchmarkFixture

from datenstrecke.engine.check import project_check
from datenstrecke.engine.payload import PreviewRequest
from datenstrecke.engine.plan import plan_create
from datenstrecke.engine.preview import preview_read
from datenstrecke.engine.workspace import Workspace


def test_check(benchmark: BenchmarkFixture, built: Workspace) -> None:
    checked = benchmark(project_check, built)
    assert len(checked.schemas) == 60
    assert not checked.diagnostics


def test_plan(benchmark: BenchmarkFixture, built: Workspace) -> None:
    """A plan that finds nothing to do has read every manifest."""
    plan = benchmark(plan_create, built, [])
    assert not plan.work


def test_preview(benchmark: BenchmarkFixture, built: Workspace) -> None:
    """The rows that a transform would write, computed from the first rows of its inputs."""
    frame, _ = benchmark(preview_read, built, PreviewRequest(node="sum_up_9"))
    assert frame.height == 1_000
