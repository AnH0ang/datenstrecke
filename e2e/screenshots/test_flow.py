import json
import re

import pytest
from playwright.sync_api import Page, Route, expect

from e2e.api import Api
from e2e.locators import add_after, add_button, card, check_passed, choose, inspector, paste
from e2e.screenshots.pictures import BRANCH, open_page, resize, shot

TRIP = {"trip_id": 90211, "bike_id": 17, "from_station": 4, "started_at": "2026-12-20T08:12:00", "minutes": 14}
# What a web service says that does not exist.
ANSWER = {
    "status": 200,
    "reason": "OK",
    "seconds": 0.31,
    "size": 13_482,
    "address": "https://api.city.example/v1/trips?since=2026-12-20&per_page=100",
    "rows": 100,
    "columns": [{"name": name, "type": "String" if name == "started_at" else "Int64"} for name in TRIP],
    "lists": [{"path": "data.items", "rows": 100}, {"path": "warnings", "rows": 0}],
    "next": "",
    "error": "",
    "text": json.dumps({"data": {"items": [TRIP]}, "meta": {"next": "c2_90311"}, "warnings": []}, indent=2) + "\n",
}


def scroll_to(page: Page, label: str) -> None:
    """Puts a field at the top of the inspector, with some space above its label."""
    field = inspector(page).locator("label, legend", has_text=label).first
    field.evaluate("item => { item.style.scrollMarginTop = '16px'; item.scrollIntoView(); }")


@pytest.fixture
def canvas(page: Page) -> None:
    """The flow of the first project, once it is checked."""
    open_page(page, "")
    expect(check_passed(page)).to_be_visible()


def test_build_plan(page: Page, playground: str) -> None:
    open_page(page, "", BRANCH, playground)
    expect(check_passed(page)).to_be_visible()
    page.get_by_role("button", name="Build", exact=True).click()
    # Nothing is built yet, so every step of the plan has work to do.
    shot(page, "build-plan", page.get_by_role("button", name=re.compile(r"^Build \d+ steps$")))


def test_web_service(page: Page, api: Api, bikeshare: str) -> None:
    service = {"type": "rest", "url": "https://api.city.example/v1", "sign_in": "none"}
    connection = {"description": "Trips of the city", "prod": service, "dev": service}
    api.post(f"/projects/{bikeshare}/connections/city", connection)
    page.route("**/connections/city/request?*", lambda route: route.fulfill(json=ANSWER))
    checked: list[str] = []

    def check_once(route: Route) -> None:
        if not checked:
            checked.append(route.fetch().text())
        route.fulfill(content_type="application/json", body=checked[0])

    # The check would ask the service for the columns. So it goes on saying what it said before the edit.
    page.route(f"**/projects/{bikeshare}/check?*", check_once)
    open_page(page, "", BRANCH, bikeshare)
    expect(check_passed(page)).to_be_visible()
    # In a flow of its own, the dataset is large enough to read.
    choose(page.get_by_role("button", name="All flows"), "New flow")
    page.get_by_role("dialog").get_by_label("Name").fill("live")
    page.get_by_role("button", name="Create").click()
    add_button(page).click()
    page.get_by_role("option", name=re.compile("^dataset")).click()
    form = inspector(page)
    form.get_by_role("button", name="data", exact=True).click()
    page.get_by_role("dialog").get_by_label("Name").fill("trips_today")
    page.keyboard.press("Enter")
    choose(form.get_by_label("Connection"), re.compile("^city"))
    form.get_by_label("Address").fill("trips")
    for name, value in {"since": "${run.date}", "per_page": "100"}.items():
        form.get_by_role("button", name="Add a parameter").click()
        form.get_by_label("Name of the parameter").last.fill(name)
        form.get_by_label("Name of the parameter").last.press("Tab")
        form.get_by_label(f"Value of {name}").fill(value)
        form.get_by_label(f"Value of {name}").press("Tab")
    form.get_by_role("button", name="Try it").click()
    form.get_by_role("button", name=re.compile(r"^data\.items")).click()
    # High enough for the answer below the form.
    resize(page, 1290)
    scroll_to(page, "Connection")
    shot(page, "web-service", form.get_by_text("100 rows with 5 columns"))
    api.post(f"/projects/{bikeshare}/connections/city/delete")


@pytest.mark.usefixtures("canvas")
def test_selected_dataset(page: Page) -> None:
    card(page, "features").click()
    shot(page, "flow-canvas", inspector(page).get_by_role("tab", name="Settings"))

    inspector(page).get_by_role("tab", name="Checks").click()
    # Higher than the other pictures, so that the last results are on it.
    resize(page, 1230)
    shot(page, "node-checks", inspector(page).get_by_role("button", name="Add check"))
    resize(page)

    page.keyboard.press("ControlOrMeta+k")
    shot(page, "command-bar", page.get_by_role("option", name="Preview the selection"))


@pytest.mark.usefixtures("canvas")
def test_add_a_transform_after_a_dataset(page: Page) -> None:
    add_after(page, "features").click()
    shot(page, "add-after", page.get_by_role("tab", name="Suggested"))


@pytest.mark.usefixtures("canvas")
def test_add_menu(page: Page) -> None:
    add_button(page).click()
    shot(page, "add-node", page.get_by_role("option", name=re.compile("^dataset")))


@pytest.mark.usefixtures("canvas")
def test_a_join_as_a_node(page: Page) -> None:
    form = inspector(page)
    add_after(page, "customers").click()
    page.get_by_role("tab", name="Combine").click()
    page.get_by_role("option", name=re.compile(r"^join\b")).first.click()
    form.get_by_role("combobox").filter(has_text="Choose a table").click()
    page.get_by_role("option", name=re.compile(r"^activity\b")).first.click()
    form.get_by_role("button", name="customer_id", exact=True).click()
    form.get_by_role("button", name="Add a condition").click()
    choose(form.get_by_label("Column here"), re.compile("^signup_date"))
    choose(form.get_by_label("Operator"), re.compile("^is on or before"))
    choose(form.get_by_label("Column there"), re.compile("^last_seen"))
    form.get_by_role("switch", name="Send the ones from here to a dataset of their own").click()
    expect(check_passed(page)).to_be_visible()
    scroll_to(page, "Key columns")
    page.get_by_role("button", name="Fit the graph").click()
    shot(page, "join-node", form.get_by_text("customers_unmatched").first)


@pytest.mark.usefixtures("canvas")
def test_typed_table(page: Page) -> None:
    paste(page, "plan\tprice\tsince\nbasic\t9.5\t2024-01-01\nplus\t19\t2024-01-01\npro\t49\t2025-06-01")
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Name", exact=True).fill("plan_prices")
    shot(page, "typed-table", dialog.get_by_role("button", name="Add the table"))


@pytest.mark.usefixtures("canvas")
def test_rename_a_column(page: Page) -> None:
    card(page, "features").click()
    inspector(page).get_by_role("tab", name="Schema").click()
    inspector(page).get_by_role("button", name="tenure_days", exact=True).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("New name").fill("days_as_customer")
    shot(page, "column-rename", dialog.get_by_role("button", name=re.compile(r"^Replace \d+ places$")))


@pytest.mark.usefixtures("canvas")
def test_notes_hidden_and_disabled(page: Page) -> None:
    card(page, "churn_by_plan").click()
    page.keyboard.press("d")
    card(page, "features_binned").click()
    page.keyboard.press("]")
    page.keyboard.press("n")
    note = "The model reads this one.\nAsk the retention team before you change the bins."
    page.get_by_label("Text of the note").fill(note)
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Close the pane").click()
    page.get_by_role("button", name="Fit the graph").click()
    page.locator("[data-canvas] .react-flow__pane").click(position={"x": 20, "y": 300})
    expect(check_passed(page)).to_be_visible()
    hidden = page.get_by_role("button", name=re.compile(r"^Show the \d+ nodes after features_binned$"))
    shot(page, "canvas-views", hidden)


@pytest.mark.usefixtures("canvas")
def test_suggested_checks(page: Page) -> None:
    card(page, "activity").click()
    inspector(page).get_by_role("tab", name="Checks").click()
    shot(page, "check-suggestions", inspector(page).get_by_role("button", name=re.compile("^Add all")))


@pytest.mark.usefixtures("canvas")
def test_the_features_of_a_model(page: Page) -> None:
    card(page, "train_churn").click()
    inspector(page).get_by_role("button", name="Set up every column").click()
    dialog = page.get_by_role("dialog")
    choose(dialog.get_by_role("combobox", name="Becomes: country"), re.compile("^Average of the target"))
    choose(dialog.get_by_role("combobox", name="Missing values: days_since_seen"), re.compile("^Mean"))
    dialog.get_by_role("button", name="Say whether days_since_seen was missing").click()
    choose(dialog.get_by_role("combobox", name="Scale: spend"), re.compile("^Standard"))
    shot(page, "feature-table", dialog.get_by_text("Changed"))


@pytest.mark.usefixtures("canvas")
def test_save(page: Page) -> None:
    card(page, "churn_by_plan").click()
    description = inspector(page).get_by_label("Description")
    description.fill("Churn rate per plan, for the weekly report.")
    # The form takes an edit when the field loses the focus.
    description.press("Tab")
    page.get_by_role("button", name=re.compile("^Save")).click()
    page.get_by_label("Message").fill("Describe churn_by_plan")
    shot(page, "save-dialog", page.get_by_role("dialog"))
