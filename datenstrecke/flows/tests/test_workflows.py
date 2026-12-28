import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal

REQUEST = {"project": "shop", "task": "preview", "node": "sum_up", "limit": 10}


def ask():
    return temporal.workflow_run("task", REQUEST, id="task", pool=temporal.INTERACTIVE, timeout=60)


def test_a_task_passes_on_its_request_and_its_answer(stand_ins):
    answer = {"rows": [{"kind": "a", "amount": 4.0}, {"kind": None, "amount": 2.0}], "truncated": False}
    stand_ins.task_execute.return_value = answer
    assert ask() == answer
    stand_ins.task_execute.assert_called_once_with(REQUEST)


def test_a_task_that_fails_is_not_tried_again(stand_ins):
    stand_ins.task_execute.side_effect = OSError("the disk is full")
    with pytest.raises(ApplicationError, match="the disk is full"):
        ask()
    stand_ins.task_execute.assert_called_once_with(REQUEST)
