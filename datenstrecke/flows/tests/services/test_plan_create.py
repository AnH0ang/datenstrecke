from datetime import date, timedelta

from django.utils import timezone

from datenstrecke.flows.services import plan_create
from datenstrecke.runs.models import NodeExecution
from datenstrecke.runs.tests.factories import NodeExecutionFactory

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
