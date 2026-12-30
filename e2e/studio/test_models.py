import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from e2e.api import PROJECT, Api

MODEL = f"/projects/{PROJECT}/models/churn_model"
# Each question loads the model on a worker.
SLOW = 90_000

# One after the other, so that no test clears what another one has just written.
pytestmark = pytest.mark.xdist_group("models")


def clear(api: Api) -> None:
    for version in api.get(MODEL, env="prod")["versions"]:
        api.post(f"{MODEL}/versions/{version['snapshot']['fingerprint']}/note", {"text": "", "tags": []})
    api.post(f"{MODEL}/card", {"purpose": "", "limitations": "", "contact": ""})


@pytest.fixture(autouse=True)
def cleared(api: Api, churn: str) -> Iterator[None]:
    """A note and a card belong to the model and not to the branch. The next run and the pictures would show them."""
    clear(api)
    yield
    clear(api)


def test_a_trained_model_can_be_judged_questioned_and_written_about(page: Page, branch: str) -> None:
    page.goto(f"{MODEL}?env={branch}")

    def tab(name: str) -> None:
        page.get_by_role("tab", name=name, exact=True).click()

    # A note and its tags show up in the list of versions.
    page.get_by_role("button", name="Add", exact=True).click()
    page.get_by_label("Note").fill("The first one")
    page.get_by_label("Tags").fill("candidate, spring")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("row", name=re.compile("candidate"))).to_be_visible()

    # The slider changes the errors, and a cell shows its rows with their reasons.
    tab("Evaluation")
    slider = page.get_by_role("slider", name="Threshold")
    expect(slider).to_have_attribute("aria-valuetext", "0.5")
    missed = page.get_by_role("button", name=re.compile("rows are True and predicted False"))
    before = missed.text_content() or ""
    slider.press("End")
    expect(missed).not_to_have_text(before)
    page.get_by_role("button", name="Best f1").click()
    missed.click()
    sheet = page.get_by_role("dialog")
    expect(sheet.get_by_text("What moved this prediction the most")).to_be_visible(timeout=SLOW)

    # One of these rows goes into the form, where the smallest change that flips it can be searched.
    sheet.get_by_role("button", name="What if it were different?").click()
    expect(page.get_by_text("The row that you picked.")).to_be_visible()
    page.get_by_role("button", name="Predict").click()
    expect(page.get_by_text("The model says")).to_be_visible(timeout=SLOW)
    page.get_by_role("button", name="Search", exact=True).click()
    page.get_by_role("button", name="Try it").first.click(timeout=SLOW)
    expect(page.get_by_text("What would change it?")).to_be_visible(timeout=SLOW)

    tab("Explanations")
    expect(page.get_by_text("Permutation importance")).to_be_visible()
    expect(page.get_by_text("Partial dependence")).to_be_visible()
    tab("Trees")
    expect(page.get_by_role("region", name="Tree").get_by_text("All rows")).to_be_visible(timeout=SLOW)
    tab("Card")
    page.get_by_label("Purpose").fill("Whom to call this week")
    page.get_by_role("button", name="Save", exact=True).click()
    paper = page.frame_locator('iframe[title^="Model card"]')
    for text in ["Whom to call this week", "The first one", "ROC curve"]:
        expect(paper.get_by_text(text)).to_be_visible()


def test_a_chosen_threshold_goes_into_the_flow(page: Page, branch: str) -> None:
    page.goto(f"{MODEL}?env={branch}")
    page.get_by_role("tab", name="Evaluation").click()
    page.get_by_role("slider", name="Threshold").press("ArrowLeft")
    page.get_by_role("button", name="Use in the flow").click()
    expect(page.get_by_text(re.compile(r"Threshold 0\.49 is set in"))).to_be_visible()
    expect(page.get_by_role("textbox", name="Threshold")).to_have_value("0.49")
