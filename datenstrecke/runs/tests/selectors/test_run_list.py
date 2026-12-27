import pytest

from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.selectors.runs import run_list
from datenstrecke.runs.tests.factories import NodeExecutionFactory, RunFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def project():
    project = ProjectFactory()
    failed = RunFactory(project=project, status=Run.Status.FAILED)
    nightly = RunFactory(project=project, status=Run.Status.SUCCEEDED, trigger="nightly")
    RunFactory(project=project, status=Run.Status.RUNNING, trigger="hourly")
    RunFactory(project=project, environment="prod")
    RunFactory()
    NodeExecutionFactory(run=failed, node="sum_up", outputs=["totals"], status=NodeExecution.Status.FAILED)
    NodeExecutionFactory(run=nightly, node="sum_up", outputs=["totals"], status=NodeExecution.Status.BUILT)
    NodeExecutionFactory(run=nightly, node="export", outputs=["out"], status=NodeExecution.Status.REUSED)
    NodeExecutionFactory(run=nightly, node="orders", outputs=["orders"], status=NodeExecution.Status.INLINED)
    return project


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, {"failed", "succeeded", "running"}),
        ({"status": "", "starter": "", "node": "", "trigger": ""}, {"failed", "succeeded", "running"}),
        ({"status": "failed"}, {"failed"}),
        ({"status": "failed,running"}, {"failed", "running"}),
        ({"starter": "person"}, {"failed"}),
        ({"starter": "trigger"}, {"succeeded", "running"}),
        ({"trigger": "nightly"}, {"succeeded"}),
        ({"node": "sum_up"}, {"failed", "succeeded"}),
        ({"node": "out"}, {"succeeded"}),
        ({"node": "totals", "starter": "trigger"}, {"succeeded"}),
    ],
)
def test_runs_of_an_environment_are_filtered(project, filters, expected):
    runs = run_list(project=project, environment="work", filters=filters)
    assert sorted(run.status for run in runs) == sorted(expected)


@pytest.mark.parametrize("filters", [{}, {"node": "totals"}])
def test_a_filter_does_not_change_the_counts(project, filters):
    run = run_list(project=project, environment="work", filters=filters).get(trigger="nightly")
    assert (run.node_count, run.node_done) == (2, 2)  # pyrefly: ignore[missing-attribute]


def test_a_run_without_steps_counts_none(project):
    run = run_list(project=project, environment="work").get(trigger="hourly")
    assert (run.node_count, run.node_done) == (0, 0)  # pyrefly: ignore[missing-attribute]
