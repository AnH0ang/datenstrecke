import asyncio

import pytest
from temporalio import workflow
from temporalio.exceptions import ActivityError, CancelledError, TimeoutError, TimeoutType

from datenstrecke.notebooks import activities
from datenstrecke.notebooks.workflows import NotebookWorkflow


@pytest.fixture
def run(monkeypatch):
    """Run the workflow of a session whose activity ends with an error. Returns what else it asks for."""

    def call(cause):
        asked = []

        async def execute_activity(activity, *given, args=(), **options):
            if activity is not activities.notebook_serve:
                asked.append((activity, *args))
                return
            names = (
                "scheduled_event_id",
                "started_event_id",
                "identity",
                "activity_type",
                "activity_id",
                "retry_state",
            )
            raise ActivityError("It failed", **dict.fromkeys(names)) from cause

        monkeypatch.setattr(workflow, "execute_activity", execute_activity)
        return asyncio.run(NotebookWorkflow().run("session")), asked

    return call


def test_a_lost_worker_ends_the_session(run):
    lost = TimeoutError("heartbeat timeout", type=TimeoutType.HEARTBEAT, last_heartbeat_details=[])
    answer, [(activity, session, reason)] = run(lost)
    assert (answer, activity, session) == ("failed", activities.notebook_session_fail, "session")
    assert reason == "The worker did not finish: heartbeat timeout"


def test_a_session_that_somebody_stops_has_saved_itself(run):
    with pytest.raises(ActivityError):
        run(CancelledError())
