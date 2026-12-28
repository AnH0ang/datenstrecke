import threading
import time

import pytest
from temporalio.client import WorkflowFailureError

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.runs.activities import beat

ID = "notebook:1"


def serve():
    return temporal.workflow_run("notebook", "1", id=ID, pool=temporal.INTERACTIVE, timeout=60)


def test_a_session_answers_how_it_ended(stand_ins):
    stand_ins.notebook_serve.return_value = "stopped"
    assert serve() == "stopped"
    stand_ins.notebook_serve.assert_called_once_with("1")


def test_a_session_that_fails_is_not_started_again(stand_ins):
    stand_ins.notebook_serve.side_effect = OSError("the disk is full")
    with pytest.raises(ApplicationError, match="the disk is full"):
        serve()
    stand_ins.notebook_serve.assert_called_once_with("1")


def test_a_stopped_session_ends_after_it_has_saved_its_changes(stand_ins):
    running, saved = threading.Event(), threading.Event()

    def edit(session_id):
        running.set()
        try:
            while True:
                beat()
                time.sleep(0.05)
        finally:
            time.sleep(0.5)
            saved.set()

    async def ended():
        await (await temporal.connected()).get_workflow_handle(ID).result()

    stand_ins.notebook_serve.side_effect = edit
    temporal.workflow_start("notebook", "1", id=ID, pool=temporal.INTERACTIVE)
    assert running.wait(30)
    temporal.workflow_cancel(ID)
    with pytest.raises(WorkflowFailureError):
        temporal.waited(ended(), timeout=60)
    assert saved.is_set()
