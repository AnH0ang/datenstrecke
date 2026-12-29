import json
from threading import BoundedSemaphore

import pytest
from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.assistant.services import change_drafts
from datenstrecke.conftest import FLOW
from datenstrecke.projects.models import MergeRequest
from datenstrecke.projects.tests.utils import save
from datenstrecke.users.tests.factories import UserFactory

ADDRESS = "api:assistant:change-draft-create"
TEXT = {"title": "Take the largest order of each kind.\n", "description": "`totals` loses the sum.\n"}


@pytest.fixture
def told(speaks) -> list[str]:
    """The model writes the same text for everything. It keeps what it was told."""
    from pydantic_ai.models.function import DeltaToolCall

    found = []

    async def write(messages, info):
        found.extend([info.instructions, messages[0].parts[-1].content])
        yield {0: DeltaToolCall(name=info.output_tools[0].name, json_args=json.dumps(TEXT), tool_call_id="c1")}

    speaks(write)
    return found


@pytest.fixture
def draft(client_of):
    def ask(user, **values):
        body = {"language_model": "gpt", "branch": "work", **values}
        return client_of(user).post(reverse(ADDRESS, args=["shop"]), body, format="json")

    return ask


def test_a_text_comes_from_the_difference_and_is_saved_nowhere(shop, gpt, owner, told, draft):
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    save(shop, owner, "Amounts are in euros", path="AGENTS.md", base=None)
    answer = draft(owner, about="amount goes away").json()
    assert (answer["title"], answer["description"]) == (
        "Take the largest order of each kind",
        "`totals` loses the sum.",
    )
    assert answer["usage"]["output"] > 0
    instructions, facts = told
    # The person can see all of the facts.
    assert answer["sent"] == facts
    assert "- changed: the transform sum_up (query) in flows/main.yaml" in facts
    assert "-          agg: {amount: SUM(amount)}\n+          agg: {amount: MAX(amount)}" in facts
    assert "amount goes away" in facts
    assert "owner@example.com" not in facts
    assert "Amounts are in euros" in instructions
    assert not MergeRequest.objects.exists()


@pytest.mark.parametrize("sees_rows", [False, True])
def test_rows_in_a_file_go_only_where_the_switch_allows_it(shop, gpt, owner, told, draft, sees_rows):
    save(shop, owner, "kind,amount\nsecret,4.0\n", path="tests/fixtures/out.csv", base=None)
    gpt.sees_rows = sees_rows
    gpt.save()
    user = UserFactory()
    BindingFactory(user=user, role_name="developer", project=shop, environments="dev")
    answer = draft(user).json()
    assert ("secret" in told[1]) == sees_rows
    assert "tests/fixtures/out.csv (added)" in answer["sent"]


def test_who_may_not_see_rows_sends_none(shop, gpt, owner, told, draft):
    save(shop, owner, "kind,amount\nsecret,4.0\n", path="tests/fixtures/out.csv", base=None)
    gpt.sees_rows = True
    gpt.save()
    user = UserFactory()
    # The role counts in prod only, so on the branch this person sees no rows.
    BindingFactory(user=user, role_name="operator", project=shop, environments="prod")
    assert draft(user).status_code == 200
    assert "secret" not in told[1]


def test_what_cannot_be_drafted_says_why(shop, gpt, owner, told, draft, speaks, monkeypatch):
    def refused(**values):
        return draft(owner, **values).json()["errors"][0]["code"]

    assert refused() == "nothing_changed"
    assert refused(branch="nope") == "unknown_ref"
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    viewer = UserFactory()
    BindingFactory(user=viewer, role_name="viewer", project=shop, environments="all")
    assert draft(viewer).status_code == 403

    async def fail(messages, info):
        from pydantic_ai.exceptions import ModelHTTPError

        raise ModelHTTPError(401, "gpt", {"error": {"message": "Incorrect key"}})
        yield ""

    speaks(fail)
    seats = BoundedSemaphore(1)
    monkeypatch.setattr(change_drafts, "SEATS", seats)
    # The seat is free again after an error.
    assert [refused(), refused()] == ["language_model", "language_model"]
    with seats:
        assert refused() == "assistant_busy"


def test_a_long_difference_is_cut_and_says_so(shop, gpt, owner, told, draft):
    save(shop, owner, "x = 1\n" * 5000, path="steps/a.py", base=None)
    sent = draft(owner).json()["sent"]
    assert len(sent) < 7000
    assert "left out, because it is too long" in sent
