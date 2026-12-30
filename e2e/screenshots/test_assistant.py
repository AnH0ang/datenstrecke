from playwright.sync_api import Page, expect

from e2e.answers import calls, play_answers, says
from e2e.api import PROJECT, Api
from e2e.locators import check_passed
from e2e.screenshots.pictures import open_page, shot

SPEND = """
transforms:
  sum_spend:
    type: query
    inputs: {data: events}
    outputs: {data: spend_by_customer}
    ops:
      - filter: kind = 'purchase'
      - group_by: {by: [customer_id], agg: {purchases: COUNT(*), spend: SUM(amount)}}
datasets:
  spend_by_customer:
    checks: [{unique: [customer_id]}]
"""
SPEND_ANSWER = """\
`spend_by_customer` has the number of purchases and their sum for each customer, from `events`. A check makes sure \
that every customer is there once.

Customers without a purchase are not in it. Should they be there with 0?"""

GROUPED = """
transforms:
  summarize_activity:
    type: query
    inputs: {data: events}
    outputs: {data: activity}
    ops:
      - filter: ts >= ${params.train_start}
      - group_by:
          by: [customer_id]
          agg:
            n_events: COUNT(*)
            n_purchases: COUNT(*) FILTER (WHERE kind = 'purchase')
            spend: SUM(amount)
            last_seen: MAX(ts)
"""
GROUPED_ANSWER = """\
`features` has several rows for the same customer. `summarize_activity` groups by customer **and** kind of event, so \
`activity` has a row for each kind, and `join_features` repeats the customer for each of them.

I group by `customer_id` alone again. Save the flow and build it to see whether `features` passes now."""


# The answers are played, so nothing is sent to this address.
MODEL = {"type": "openai", "model": "gpt", "base_url": "https://models.example.com/v1", "api_key": "unused"}


def test_the_assistant(page: Page, api: Api) -> None:
    api.post(f"/projects/{PROJECT}/language-models/gpt", MODEL)
    play_answers(
        page,
        calls("flow_get", {}),
        calls("dataset_get", {"name": "events"}),
        calls("nodes_set", {"yaml": SPEND, "flow": "flows/features.yaml"}),
        says(SPEND_ANSWER),
    )
    open_page(page, "")
    page.goto(f"{page.url}&flow=flows/features.yaml")
    page.get_by_role("button", name="Assistant", exact=True).click()
    pane = page.get_by_role("region", name="Assistant")
    pane.get_by_label("Message to the assistant").fill("How much did each customer spend? Count purchases only")
    page.keyboard.press("Enter")
    expect(pane.get_by_text("2 changes")).to_be_visible(timeout=60_000)
    page.get_by_role("button", name="Fit the graph").click()
    shot(page, "assistant", check_passed(page))
    api.post(f"/projects/{PROJECT}/language-models/gpt/delete")


def test_a_failed_run_is_explained(page: Page, api: Api, playground: str) -> None:
    api.post(f"/projects/{playground}/language-models/gpt", MODEL)
    play_answers(page, calls("nodes_set", {"yaml": GROUPED, "flow": "flows/features.yaml"}), says(GROUPED_ANSWER))
    open_page(page, "/runs", "events-by-kind", playground)
    page.get_by_role("table").get_by_role("link").first.click()
    page.get_by_role("button", name="Explain", exact=True).first.click()
    pane = page.get_by_role("region", name="Assistant")
    expect(pane.get_by_text("1 change")).to_be_visible(timeout=60_000)
    page.get_by_role("button", name="Fit the graph").click()
    shot(page, "assistant-explains", check_passed(page))
    api.post(f"/projects/{playground}/language-models/gpt/delete")
