from datetime import date, timedelta

from django.utils import timezone

from datenstrecke.flows.services.plans import plan_create
from datenstrecke.runs.models import NodeExecution
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.runs.tests.factories import NodeExecutionFactory
from datenstrecke.runs.tests.utils import build, edit

VALUES = {"targets": [], "force": False, "params": {}, "run_date": None}


def test_a_plan_says_how_long_steps_usually_take(shop, inline):
    now = timezone.now()
    NodeExecutionFactory(
        run__project=shop,
        node="sum_up",
        status=NodeExecution.Status.BUILT,
        started_at=now - timedelta(seconds=30),
        finished_at=now,
    )
    plan = plan_create(project=shop, environment="work", **VALUES)
    steps = {step["node"]: (step["action"], step["usual_duration"]) for step in plan["steps"]}
    assert steps == {"orders": ("inline", None), "sum_up": ("build", 30.0), "export": ("build", None)}
    assert NodeExecution.objects.count() == 1


def test_a_plan_takes_a_day_and_targets(shop, inline):
    values = {**VALUES, "run_date": date(2026, 1, 31), "targets": ["totals"]}
    plan = plan_create(project=shop, environment="prod", ref="work", **values)
    assert (plan["run_date"], plan["environment"]) == ("2026-01-31", "prod")
    assert {step["node"] for step in plan["steps"]} == {"orders", "sum_up"}


def found_in(project, environment, **values):
    plan = plan_create(project=project, environment=environment, **{**VALUES, **values})
    return {step["node"]: (step["action"], step["settled"], step["found_in"]) for step in plan["steps"]}


def test_a_plan_says_where_it_finds_a_snapshot(shop, owner, inline):
    assert found_in(shop, "work")["sum_up"] == ("build", False, "")
    build(shop, owner, inline)
    assert found_in(shop, "work")["sum_up"] == ("reuse", True, "work")
    # prod has none of its own yet, so it takes the one of the branch.
    assert found_in(shop, "prod", ref="work")["sum_up"] == ("reuse", False, "work")


def test_a_snapshot_that_waits_in_prod_is_not_taken_from_a_branch(shop, owner, inline):
    edit(shop, owner, "- unique: [kind]", "- approval: prod")
    build(shop, owner, inline)
    run = branch_publish(project=shop, branch="work", build=True, actor=owner).run
    assert inline(str(run.id)) == "waiting"
    plan = plan_create(project=shop, environment="prod", **VALUES)
    [step] = [step for step in plan["steps"] if step["node"] == "sum_up"]
    assert (step["action"], step["found_in"], step["reason"]) == ("reuse", "prod", "waits for an approval")
