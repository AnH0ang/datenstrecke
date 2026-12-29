"""Workflows that were running during an update go on. Temporal replays what they did with the new code.

A history comes from the code before the change: `handle.fetch_history()` while the workflow is still running.
`planning_keeps_failing` comes from the code that ends such a run, so it also shows that the run is ended.
"""

import asyncio
import json
from pathlib import Path

import pytest
from temporalio.client import WorkflowHistory
from temporalio.worker import Replayer

from datenstrecke.runs.workflows import WORKFLOWS

HISTORIES = Path(__file__).parent / "histories"


@pytest.mark.parametrize("name", ["trigger_waits_for_its_run", "planning_keeps_failing"])
def test_a_running_workflow_survives_an_update(name):
    history = WorkflowHistory.from_json(name, json.loads((HISTORIES / f"{name}.json").read_text()))
    result = asyncio.run(Replayer(workflows=WORKFLOWS).replay_workflow(history, raise_on_replay_failure=False))
    assert result.replay_failure is None
