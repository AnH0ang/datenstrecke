import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Page, Request, Route, expect

from e2e.answers import calls, play_answers, says
from e2e.api import PROJECT, Api
from e2e.locators import card, check_passed

SPEND = """
transforms:
  sum_spend:
    type: query
    inputs: {data: events}
    outputs: {data: spend}
    ops:
      - group_by: {by: [customer_id], agg: {spent: SUM(amount)}}
"""


@pytest.fixture
def model(api: Api, branch: str) -> Iterator[None]:
    """The model that the answers of a test are played for. It is asked nothing."""
    address = f"/projects/{PROJECT}/language-models/{branch}"
    api.post(address, {"type": "openai", "model": "none", "base_url": "http://localhost:9/v1"})
    yield
    api.post(f"{address}/delete")


def test_connect_a_model_let_the_assistant_change_the_flow_and_undo_it(page: Page, api: Api, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}/settings/assistant?env={branch}")
    page.get_by_role("button", name="Connect a model").first.click()
    page.get_by_label("Name", exact=True).fill("play")
    page.get_by_label("Address").fill("http://localhost:9/v1")
    page.get_by_label("Model", exact=True).fill("none")
    page.get_by_role("button", name="Save and test").click()
    # Nobody listens at this address, and the test says so.
    expect(page.get_by_text("Failed", exact=True)).to_be_visible()

    play_answers(
        page,
        calls("nodes_set", {"yaml": SPEND, "flow": "flows/features.yaml"}),
        says("`spend` has what each customer spent."),
    )
    page.goto(f"/projects/{PROJECT}?env={branch}&flow=flows/features.yaml")
    page.get_by_role("button", name="Assistant", exact=True).click()
    pane = page.get_by_role("region", name="Assistant")
    field = pane.get_by_label("Message to the assistant")
    # An @ offers the names of the flow.
    field.fill("Sum up the amounts in @eve")
    page.get_by_role("option", name="events").click()
    expect(field).to_have_value("Sum up the amounts in `events` ")
    field.press("Enter")

    expect(pane.get_by_text("2 changes")).to_be_visible(timeout=60_000)
    expect(card(page, "spend")).to_be_visible()
    expect(check_passed(page)).to_be_visible()

    pane.get_by_role("button", name="Undo").click()
    expect(card(page, "spend")).to_have_count(0)
    expect(pane.get_by_text("Undone")).to_be_visible()

    # Python code runs on a worker with every check, so it waits for a yes.
    code = "def double(events):\n    return events"
    doubled = {"type": "python", "inputs": {"events": "events"}, "outputs": {"data": "doubled"}, "code": code}
    doubles = {"yaml": json.dumps({"transforms": {"double": doubled}})}
    play_answers(page, calls("nodes_set", doubles), says("Then without code."), calls("nodes_set", doubles))
    field.fill("Double them")
    field.press("Enter")
    expect(pane.get_by_text("def double(events):")).to_be_visible()
    pane.get_by_role("button", name="Don't allow").click()
    expect(pane.get_by_text("Then without code.")).to_be_visible()
    expect(card(page, "doubled")).to_have_count(0)
    field.fill("With code, please")
    field.press("Enter")
    pane.get_by_role("button", name="Allow", exact=True).click()
    expect(card(page, "doubled")).to_be_visible()

    # main is read-only, so the assistant only answers there.
    page.goto(f"/projects/{PROJECT}?env=prod")
    expect(pane.get_by_role("radio", name="Build")).to_be_disabled()
    api.post(f"/projects/{PROJECT}/language-models/play/delete")


@pytest.mark.usefixtures("model")
def test_a_failed_build_is_explained_and_the_change_lands_on_the_canvas(page: Page, api: Api, branch: str) -> None:
    # Two rows for one customer, which the check of the dataset refuses.
    api.edit(branch, "flows/features.yaml", "by: [customer_id]", "by: [customer_id, kind]")
    run = api.build(branch, "features", end="failed")
    asked: list[str] = []

    def listen(sent: Request) -> None:
        if sent.url.endswith("/answers"):
            asked.append(sent.post_data or "")

    page.on("request", listen)
    play_answers(
        page,
        calls("nodes_set", {"yaml": SPEND, "flow": "flows/features.yaml"}),
        says("`features` has a customer twice."),
    )
    page.goto(f"/projects/{PROJECT}/runs/{run}?env={branch}")
    page.get_by_role("button", name="Explain", exact=True).first.click()
    pane = page.get_by_role("region", name="Assistant")
    expect(pane.get_by_text(f"failed in run {run[-6:]}")).to_be_visible()
    expect(pane.get_by_text("2 changes")).to_be_visible(timeout=60_000)
    # The model was told what failed, and nothing of the log, because it may not see rows.
    assert "rows repeat an earlier key" in asked[0]
    assert "Not given, because rows may not be sent" in asked[0]
    pane.get_by_role("button", name="Undo").click()
    expect(pane.get_by_text("Undone")).to_be_visible()


@pytest.mark.usefixtures("model")
def test_descriptions_are_read_one_by_one_before_they_are_in_the_flow(page: Page, branch: str) -> None:
    events = {
        "node": "events",
        "description": "What customers did",
        "columns": {"kind": "A guess", "amount": "In euros"},
    }
    play_answers(page, calls("descriptions_propose", {"descriptions": [events]}), says("They are in the flow."))
    page.goto(f"/projects/{PROJECT}?env={branch}&node=events&tab=schema")
    page.get_by_role("button", name="Describe", exact=True).click(timeout=60_000)
    review = page.get_by_role("form", name="Proposed descriptions")
    review.get_by_role("textbox", name="Description of events.amount").fill("The price in euros")
    review.get_by_role("checkbox", name="Take the description of events.kind").click()
    review.get_by_role("button", name="Accept 2 of 3").click()
    expect(page.get_by_text("They are in the flow.")).to_be_visible()
    page.get_by_role("radio", name="Inspector").click()
    expect(page.get_by_role("textbox", name="Description of amount")).to_have_value("The price in euros")
    expect(page.get_by_role("textbox", name="Description of kind")).to_have_value("")


@pytest.mark.usefixtures("model")
def test_another_chat_is_opened_renamed_and_deleted(page: Page) -> None:
    now = datetime.now(UTC).isoformat()
    explain = {"id": "0198c0de-0000-7000-8000-000000000001", "title": "Explain this flow"}
    add = {"id": "0198c0de-0000-7000-8000-000000000002", "title": "Add a filter"}
    chats = [{**chat, "created_at": now, "updated_at": now} for chat in (explain, add)]
    messages = [
        {"id": "m1", "role": "user", "parts": [{"type": "text", "text": "Add a filter"}]},
        {"id": "m2", "role": "assistant", "parts": [{"type": "text", "text": "Which rows do you need?"}]},
    ]

    def rename(route: Route) -> None:
        chats[1]["title"] = json.loads(route.request.post_data or "")["title"]
        route.fulfill(json={"id": chats[1]["id"], "title": chats[1]["title"]})

    def delete(route: Route) -> None:
        chats.pop()
        route.fulfill(json={"deleted": True})

    # Played as well, because only an answer of a model makes a chat.
    page.route(
        re.compile(r"/conversations(\?.*)?$"), lambda route: route.fulfill(json={"next": None, "results": chats})
    )
    page.route("**/conversations/latest", lambda route: route.fulfill(json={"id": None, "messages": []}))
    page.route(
        re.compile(r"/conversations/0[^/]+$"), lambda route: route.fulfill(json={**chats[1], "messages": messages})
    )
    page.route("**/conversations/*/update", rename)
    page.route("**/conversations/*/delete", delete)
    page.goto(f"/projects/{PROJECT}?env=prod")
    page.get_by_role("button", name="Assistant", exact=True).click()
    page.get_by_role("button", name="Chats").click()
    page.get_by_role("button", name=re.compile("^Add a filter")).click()
    answer = page.get_by_text("Which rows do you need?")
    expect(answer).to_be_visible()
    page.get_by_role("button", name="Chats").click()
    row = page.get_by_role("listitem").filter(has_text="Add a filter")
    row.get_by_role("button", name="Rename").click()
    page.get_by_label("Name", exact=True).fill("Filters")
    page.get_by_role("dialog").get_by_role("button", name="Rename").click()
    renamed = page.get_by_role("listitem").filter(has_text="Filters")
    renamed.get_by_role("button", name="Delete").click()
    page.get_by_role("alertdialog").get_by_role("button", name="Delete").click()
    expect(renamed).to_have_count(0)
    page.get_by_role("button", name="Back to the chat").click()
    expect(answer).to_have_count(0)
