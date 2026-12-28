import asyncio
import threading
import time
from datetime import UTC, datetime
from unittest.mock import call

import pytest
from temporalio import activity
from temporalio.client import ScheduleBackfill

from datenstrecke.integrations import temporal
from datenstrecke.runs.activities import beat
from datenstrecke.runs.services.runs import Step

RUN = "run"


@pytest.fixture
def activities(stand_ins):
    """Every step is good, unless the test says otherwise."""
    stand_ins.node_execute.return_value = "good"
    stand_ins.node_fail.return_value = None
    stand_ins.run_finish.side_effect = lambda run_id, cancelled: "cancelled" if cancelled else "finished"
    return stand_ins


def step(node, *needs, pool=temporal.DEFAULT, retries=0):
    return Step(node=node, needs=[*needs], pool=pool, retries=retries, timeout=60)


def build():
    return temporal.workflow_run("build", RUN, id=RUN, pool=temporal.DEFAULT, timeout=60)


def start():
    temporal.workflow_start("build", RUN, id=RUN)


def decide(node):
    temporal.workflow_signal(RUN, "decide", node)


def result(id=RUN):
    async def wait():
        return await (await temporal.connected()).get_workflow_handle(id).result()

    return temporal.waited(wait(), timeout=60)


def settle():
    """Wait until the run can only go on after a signal: no activity is left, and nothing for the workflow to do."""

    async def wait():
        handle = (await temporal.connected()).get_workflow_handle(RUN)
        while True:
            state = (await handle.describe()).raw_description
            if not state.pending_activities and not state.HasField("pending_workflow_task"):
                return
            await asyncio.sleep(0.05)

    temporal.waited(wait(), timeout=60)


def work_until_cancelled(running, stopped):
    running.set()
    try:
        while True:
            beat()
            time.sleep(0.05)
    finally:
        stopped.set()


def executed(activities):
    return sorted(each.args[1] for each in activities.node_execute.call_args_list)


def test_a_step_starts_when_everything_it_needs_has_ended(activities):
    ended, before, together = set(), {}, threading.Barrier(2)

    def execute(run_id, node):
        before[node] = set(ended)
        if node in ("left", "right"):
            together.wait(30)  # Only passes when both run at the same time.
        ended.add(node)
        return "good"

    activities.run_plan.return_value = [
        step("top"),
        step("left", "top"),
        step("right", "top"),
        step("bottom", "left", "right"),
    ]
    activities.node_execute.side_effect = execute
    assert build() == "finished"
    assert before == {"top": set(), "left": {"top"}, "right": {"top"}, "bottom": {"top", "left", "right"}}
    assert activities.mock_calls[0] == call.run_plan(RUN)
    assert activities.mock_calls[-1] == call.run_finish(RUN, False)


def test_nothing_after_a_failed_step_is_executed(activities):
    activities.run_plan.return_value = [step("bad"), step("next", "bad"), step("last", "next"), step("other")]
    activities.node_execute.side_effect = lambda run_id, node: "failed" if node == "bad" else "good"
    assert build() == "finished"
    assert executed(activities) == ["bad", "other"]
    activities.run_finish.assert_called_once_with(RUN, False)


def test_a_step_runs_on_the_workers_of_its_pool(activities):
    pools = {}

    def execute(run_id, node):
        pools[node] = activity.info().task_queue
        return "good"

    activities.run_plan.return_value = [step("here"), step("there", pool=temporal.INTERACTIVE)]
    activities.node_execute.side_effect = execute
    build()
    assert pools == {"here": temporal.DEFAULT, "there": temporal.INTERACTIVE}


def test_a_step_waits_for_a_decision_and_runs_again_when_approved(activities):
    activities.run_plan.return_value = [step("model"), step("next", "model")]
    activities.node_execute.side_effect = ["waiting", "good", "good"]
    activities.approval_apply.return_value = "approved"
    start()
    settle()
    assert activities.mock_calls == [call.run_plan(RUN), call.node_execute(RUN, "model")]
    decide("model")
    assert result() == "finished"
    assert activities.mock_calls[2:] == [
        call.approval_apply(RUN, "model"),
        call.node_execute(RUN, "model"),
        call.node_execute(RUN, "next"),
        call.run_finish(RUN, False),
    ]


def test_a_rejected_step_does_not_run_again(activities):
    activities.run_plan.return_value = [step("model"), step("next", "model")]
    activities.node_execute.return_value = "waiting"
    activities.approval_apply.return_value = "failed"
    start()
    settle()
    decide("model")
    assert result() == "finished"
    assert activities.mock_calls == [
        call.run_plan(RUN),
        call.node_execute(RUN, "model"),
        call.approval_apply(RUN, "model"),
        call.run_finish(RUN, False),
    ]


def test_a_decision_is_not_lost_when_it_comes_before_the_step_has_ended(activities):
    decided = threading.Event()

    def execute(run_id, node):
        assert decided.wait(30)
        return "waiting"

    activities.run_plan.return_value = [step("model")]
    activities.node_execute.side_effect = execute
    activities.approval_apply.return_value = "failed"
    start()
    decide("model")
    decided.set()
    assert result() == "finished"
    activities.approval_apply.assert_called_once_with(RUN, "model")


def test_a_step_waits_until_the_last_of_its_datasets_is_decided(activities):
    activities.run_plan.return_value = [step("model")]
    activities.node_execute.side_effect = ["waiting", "good"]
    activities.approval_apply.side_effect = ["waiting", "approved"]
    start()
    settle()
    decide("model")
    settle()
    assert activities.approval_apply.call_count == 1
    assert executed(activities) == ["model"]
    decide("model")
    assert result() == "finished"
    assert executed(activities) == ["model", "model"]


def test_a_decision_counts_for_its_own_step_only(activities):
    activities.run_plan.return_value = [step("one"), step("two")]
    activities.node_execute.return_value = "waiting"
    activities.approval_apply.return_value = "failed"
    start()
    settle()
    decide("two")
    settle()
    assert activities.approval_apply.mock_calls == [call(RUN, "two")]
    activities.run_finish.assert_not_called()
    decide("one")
    assert result() == "finished"


def test_a_step_that_keeps_failing_is_recorded_with_its_reason(activities):
    activities.run_plan.return_value = [step("bad", retries=1), step("next", "bad")]
    activities.node_execute.side_effect = OSError("the disk is full")
    assert build() == "finished"
    assert activities.mock_calls == [
        call.run_plan(RUN),
        call.node_execute(RUN, "bad"),
        call.node_execute(RUN, "bad"),
        call.node_fail(RUN, "bad", "OSError: the disk is full"),
        call.run_finish(RUN, False),
    ]


def test_a_step_that_fails_once_is_tried_again(activities):
    activities.run_plan.return_value = [step("shaky", retries=1), step("next", "shaky")]
    activities.node_execute.side_effect = [OSError("the disk is full"), "good", "good"]
    assert build() == "finished"
    assert executed(activities) == ["next", "shaky", "shaky"]
    activities.node_fail.assert_not_called()


def test_a_cancelled_run_stops_its_step_and_then_finishes(activities):
    running, stopped = threading.Event(), threading.Event()
    activities.run_plan.return_value = [step("long"), step("next", "long")]
    activities.node_execute.side_effect = lambda run_id, node: work_until_cancelled(running, stopped)
    activities.run_finish.side_effect = lambda run_id, cancelled: f"{cancelled=} {stopped.is_set()=}"
    start()
    assert running.wait(30)
    temporal.workflow_cancel(RUN)
    assert result() == "cancelled=True stopped.is_set()=True"
    assert executed(activities) == ["long"]
    activities.node_fail.assert_not_called()


def test_a_run_can_be_cancelled_while_it_is_planned(activities):
    running, stopped = threading.Event(), threading.Event()
    activities.run_plan.side_effect = lambda run_id: work_until_cancelled(running, stopped)
    start()
    assert running.wait(30)
    temporal.workflow_cancel(RUN)
    assert result() == "cancelled"
    assert stopped.wait(30)
    activities.run_plan.assert_called_once_with(RUN)
    activities.node_execute.assert_not_called()


def test_a_run_that_waits_for_a_decision_can_be_cancelled(activities):
    activities.run_plan.return_value = [step("model"), step("next", "model")]
    activities.node_execute.return_value = "waiting"
    start()
    settle()
    temporal.workflow_cancel(RUN)
    assert result() == "cancelled"
    assert executed(activities) == ["model"]
    activities.approval_apply.assert_not_called()


def test_a_trigger_without_a_run_does_nothing(activities):
    activities.trigger_fire.return_value = None
    assert temporal.workflow_run("trigger", "shop", "nightly", id="t", pool=temporal.DEFAULT, timeout=60) == "nothing"
    activities.run_plan.assert_not_called()


def test_a_trigger_lasts_as_long_as_its_run(activities):
    activities.trigger_fire.return_value = RUN
    activities.run_plan.return_value = [step("only")]
    before = datetime.now(UTC)
    assert temporal.workflow_run("trigger", "shop", "nightly", id="t", pool=temporal.DEFAULT, timeout=60) == "finished"
    slug, name, scheduled_at = activities.trigger_fire.call_args.args
    assert (slug, name) == ("shop", "nightly")
    assert before <= datetime.fromisoformat(scheduled_at) <= datetime.now(UTC)
    # The build has the id of its run, so it can be cancelled like any other.
    assert result(RUN) == "finished"


def test_a_schedule_hands_over_the_time_it_was_due(activities):
    fired = threading.Event()
    activities.trigger_fire.side_effect = lambda *args: fired.set()
    temporal.schedule_set(
        "t", workflow="trigger", args=["shop", "nightly"], cron="0 4 * * *", timezone="UTC", paused=True
    )

    async def backfill():
        day = datetime(2026, 1, 1, tzinfo=UTC)
        handle = (await temporal.connected()).get_schedule_handle("t")
        await handle.backfill(ScheduleBackfill(start_at=day, end_at=day.replace(hour=23)))

    temporal.waited(backfill())
    assert fired.wait(30)
    activities.trigger_fire.assert_called_once_with("shop", "nightly", "2026-01-01T04:00:00+00:00")


def test_the_retention_answers_how_many_snapshots_went(activities):
    activities.snapshots_collect.return_value = 3
    assert temporal.workflow_run("retention", id="r", pool=temporal.DEFAULT, timeout=60) == 3
