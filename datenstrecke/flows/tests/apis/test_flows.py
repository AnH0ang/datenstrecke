from django.urls import reverse
from rest_framework.test import APIClient


def test_a_plan_is_shown_without_a_run(shop, owner, client_of, inline):
    address = reverse("api:flows:plan-create", args=["shop"], query={"env": "work"})
    plan = client_of(owner).post(address, {"targets": ["totals"], "run_date": "2026-01-31"}, format="json").json()
    assert (plan["run_date"], [step["node"] for step in plan["steps"]]) == ("2026-01-31", ["orders", "sum_up"])


def test_the_code_of_a_transform(shop, owner, client_of):
    address = reverse("api:flows:code-get", args=["shop"], query={"env": "work"})
    answer = client_of(owner).post(address, {"node": "sum_up"}, format="json").json()
    assert "group_by" in answer["code"]


def test_the_schemas_are_public():
    for name in ("flow", "manifest", "connection", "check"):
        assert APIClient().get(reverse(f"api:flows:{name}-schema-get")).status_code == 200
