import json
import re
from itertools import combinations

import pytest
from playwright.sync_api import FloatRect, Page, expect

from e2e.api import PROJECT, Api
from e2e.locators import add_after, add_button, card, check_passed, choose, edge, inspector, paste, scroll_to_lines


def open_flow(page: Page, env: str) -> None:
    page.goto(f"/projects/{PROJECT}?env={env}&flow=flows/features.yaml")
    expect(card(page, "features")).to_be_visible()


def connect(page: Page, dataset: str, transform: str) -> None:
    """Drags a wire. It goes to a free input port of the transform."""
    page.get_by_role("button", name="Fit the graph").click()
    page.wait_for_timeout(400)
    # A port takes the pointer only while a wire is dragged, so the drop is on the card.
    card(page, dataset).locator(".react-flow__handle.source").drag_to(card(page, transform))
    expect(edge(page, dataset, transform)).to_have_count(1)


def save(page: Page, message: str = "") -> None:
    page.get_by_role("button", name="Save").click()
    dialog = page.get_by_role("dialog")
    if message:
        dialog.get_by_label("Message").fill(message)
    dialog.get_by_role("button", name="Save").click()
    expect(dialog).to_have_count(0)


def test_add_connect_delete_undo_save_and_build(page: Page, branch: str) -> None:
    open_flow(page, branch)

    # Add a transform that reads nothing yet. It comes with the dataset that it writes, and the check says that its
    # input is missing.
    add_button(page).click()
    page.get_by_role("option", name=re.compile("^query")).click()
    expect(card(page, "prepare").locator("[data-role=transform]")).to_be_visible()
    expect(card(page, "prepared").locator("[data-role=dataset]")).to_be_visible()
    expect(edge(page, "prepare", "prepared")).to_have_count(1)
    expect(page.get_by_role("button", name=re.compile("problem"))).to_be_visible()

    connect(page, "activity", "prepare")
    expect(check_passed(page)).to_be_visible()

    # Delete it with the keyboard, and take that back. A transform and what it writes go together.
    card(page, "prepare").click()
    page.keyboard.press("Delete")
    page.get_by_role("alertdialog").get_by_role("button", name="Delete").click()
    expect(card(page, "prepare")).to_have_count(0)
    expect(card(page, "prepared")).to_have_count(0)
    page.get_by_role("button", name="Undo").click()
    expect(card(page, "prepare")).to_be_visible()
    expect(card(page, "prepared")).to_be_visible()
    expect(edge(page, "activity", "prepare")).to_have_count(1)

    # Save one commit.
    save(page, "Add a query")

    # Build it. The plan lists the step with what it writes, and the result shows on the dataset.
    card(page, "prepare").click(button="right")
    page.get_by_role("menuitem", name=re.compile("^Build")).first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("cell", name=re.compile(r"^prepare\s*writes prepared$"))).to_be_visible()
    dialog.get_by_role("button", name=re.compile(r"^Build \d+ steps?$")).click()
    # A card shows its state only when it is large enough. Its label has the state at every zoom.
    built = card(page, "prepared").locator("[data-role=dataset]")
    expect(built).to_have_attribute("aria-label", re.compile("Built"), timeout=60_000)


def test_group_nodes_in_a_group_collapse_both_and_rename_them(page: Page, api: Api, branch: str) -> None:
    open_flow(page, branch)

    def group(node: str, name: str) -> None:
        card(page, node).click()
        page.keyboard.press("ControlOrMeta+g")
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Name").fill(name)
        dialog.get_by_role("button", name="Group", exact=True).click()
        expect(dialog).to_have_count(0)

    group("events", "customers")
    group("activity", "customers/recent")
    group("summarize_activity", "customers / recent")
    page.keyboard.press("Escape")

    # The inner group becomes a card in the frame of the outer one, and the outer one hides both.
    page.get_by_role("button", name="Collapse recent").click()
    expect(card(page, "box:customers/recent")).to_be_visible()
    expect(card(page, "summarize_activity")).to_have_count(0)
    expect(card(page, "events")).to_be_visible()
    page.get_by_role("button", name="Collapse customers").click()
    expect(card(page, "box:customers")).to_be_visible()
    expect(card(page, "events")).to_have_count(0)
    card(page, "box:customers").click()
    expect(card(page, "box:customers/recent")).to_be_visible()

    # Another path takes everything in the group along, and what is collapsed stays so.
    page.get_by_role("button", name="Actions for customers").click()
    page.get_by_role("menuitem", name="Rename or move").click()
    page.get_by_role("dialog").get_by_label("Name").fill("people")
    page.get_by_role("dialog").get_by_role("button", name="Save").click()
    expect(card(page, "box:people/recent")).to_be_visible()
    save(page, "Group what is about customers")
    file = api.get(f"{api.project}/files/flows/features.yaml", ref=branch)["content"]
    assert file.count("group: people/recent") == 2
    assert file.count("group: people\n") == 1

    # Without its frame, the nodes of the inner group are in the outer one.
    card(page, "box:people/recent").click(button="right")
    page.get_by_role("menuitem", name="Ungroup").click()
    expect(card(page, "summarize_activity")).to_be_visible()
    expect(page.get_by_role("button", name="Collapse people")).to_be_visible()
    expect(page.get_by_role("button", name="Collapse recent")).to_have_count(0)


def test_take_over_what_somebody_else_has_saved(page: Page, api: Api, branch: str) -> None:
    open_flow(page, branch)
    card(page, "bin_recency").click()
    page.keyboard.press("d")
    expect(card(page, "bin_recency").locator("[data-role=transform]")).to_have_attribute(
        "aria-label", re.compile("Disabled")
    )

    # Both sides change the same file in other lines, and the other side saves first.
    largest = ("ORDER BY churn_rate DESC", "ORDER BY customers DESC")
    api.edit(branch, "flows/features.yaml", *largest, "List the largest plans first")
    api.edit(branch, "flows/model.yaml", "datasets:\n", "datasets:\n  # New here.\n", "Say something about the model")
    newer = page.get_by_role("status").filter(has_text="saved a newer version of")
    # The page asks for a newer version twice a minute.
    expect(newer).to_be_visible(timeout=45_000)
    newer.get_by_role("button", name="See the change").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text("List the largest plans first")).to_be_visible()
    expect(dialog.get_by_text("ORDER BY customers DESC")).to_be_visible()
    dialog.get_by_role("radio", name="flows/model.yaml").click()
    expect(dialog.get_by_text("# New here.")).to_be_visible()
    dialog.get_by_role("button", name="Take it into my edit").click()
    expect(newer).to_have_count(0)

    # Undo takes back the own edit alone. With it again, both are saved.
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Undo").click()
    page.get_by_role("button", name="Redo").click()
    save(page, "Leave out the bins")
    saved = api.get(f"{api.project}/files/flows/features.yaml", ref=branch)["content"]
    assert "ORDER BY customers DESC" in saved
    assert "enabled: false" in saved


def test_the_port_of_a_dataset_adds_a_transform_with_a_click_or_with_a_wire_that_is_let_go(
    page: Page, branch: str
) -> None:
    open_flow(page, branch)
    picker = page.get_by_role("dialog", name="Add a transform")
    options = picker.get_by_role("option")

    # A click offers a few choices. A text searches all of them, also by what they are for.
    add_after(page, "features").click()
    expect(options).to_have_count(4)
    page.keyboard.type("duplicates")
    expect(options).to_have_text([re.compile("^unique")])
    picker.get_by_role("combobox").fill("prepare")
    expect(options).to_have_text([re.compile("^query")])
    page.keyboard.press("Enter")
    expect(edge(page, "features", "prepare_features")).to_have_count(1)
    expect(edge(page, "prepare_features", "features_prepared")).to_have_count(1)
    expect(picker).to_have_count(0)

    # A wire that is let go on the empty canvas does the same there.
    page.get_by_role("button", name="Fit the graph").click()
    page.wait_for_timeout(400)
    start = add_after(page, "activity").bounding_box()
    canvas = page.locator("[data-canvas]").bounding_box()
    assert start
    assert canvas
    page.mouse.move(start["x"] + start["width"] / 2, start["y"] + start["height"] / 2)
    page.mouse.down()
    page.mouse.move(start["x"] + 60, canvas["y"] + 90, steps=5)
    page.mouse.move(start["x"] + 80, canvas["y"] + 80, steps=5)
    page.mouse.up()
    expect(picker).to_be_visible()
    # Escape takes it back, and nothing was added.
    page.keyboard.press("Escape")
    expect(picker).to_have_count(0)
    expect(edge(page, "activity", "split_activity")).to_have_count(0)

    add_after(page, "activity").click()
    picker.get_by_role("tab", name="Rows").click()
    picker.get_by_role("option", name=re.compile("^split")).click()
    expect(edge(page, "activity", "split_activity")).to_have_count(1)


def test_the_form_of_a_train_auto_transform_says_what_is_compared_and_how_it_is_measured(
    page: Page, branch: str
) -> None:
    page.goto(f"/projects/{PROJECT}?env={branch}&flow=flows/model.yaml&node=churn_train")
    add_after(page, "churn_train").click()
    page.keyboard.type("automl")
    picker = page.get_by_role("dialog", name="Add a transform")
    picker.get_by_role("option", name=re.compile("^train_auto")).click()
    form = inspector(page)

    # The check knows the columns, and says that the target is missing.
    expect(page.get_by_role("button", name=re.compile("problem"))).to_be_visible(timeout=60_000)
    choose(form.get_by_label("Target"), re.compile("^churned"))
    # The algorithms of the preset are on. Taking one away makes the others a choice.
    form.get_by_role("radio", name=re.compile("^Interpretable")).click()
    expect(form.get_by_role("button", name="Lasso")).to_have_attribute("aria-pressed", "true")
    form.get_by_role("button", name="Lasso").click()
    form.get_by_role("button", name="Change the search").click()
    choose(form.get_by_role("combobox").filter(has_text="Hold out a share"), "Cross-validate in folds")
    choose(form.get_by_role("combobox").filter(has_text="Divide the rows at random"), re.compile("^By key"))
    choose(form.get_by_role("button", name="Add a key column"), re.compile("^customer_id"))
    page.keyboard.press("Escape")
    # An interval belongs to a regression, so a classifier is not asked for one.
    form.get_by_role("button", name=re.compile("^Weights, limits")).click()
    expect(form.get_by_text("Prediction interval")).to_have_count(0)
    choose(form.get_by_label("Rare classes"), "Rows of rare classes count more")
    expect(check_passed(page)).to_be_visible(timeout=60_000)

    form.get_by_role("tab", name="YAML").click()
    for line in [
        "preset: interpretable",
        "algorithms: [decision_tree, linear]",
        "trials: 20",
        "validation: {folds: 5, by: [customer_id]}",
        "balance: weights",
    ]:
        expect(form.get_by_text(line)).to_be_visible()


def test_the_form_of_a_train_forecast_transform_says_what_the_columns_mean(page: Page, branch: str) -> None:
    open_flow(page, branch)
    picker = page.get_by_role("dialog", name="Add a transform")
    add_after(page, "events").click()
    page.keyboard.type("time series")
    picker.get_by_role("option", name=re.compile("^train_forecast")).click()
    form = inspector(page)

    # Only a number can be forecast, and only a date or a time says when.
    expect(page.get_by_role("button", name=re.compile("problem"))).to_be_visible(timeout=60_000)
    choose(form.get_by_label("Target"), re.compile("^amount"))
    choose(form.get_by_label("Date or time"), re.compile("^ts"))
    form.get_by_label("One series for each").click()
    expect(page.get_by_role("option", name=re.compile("^(amount|ts)"))).to_have_count(0)
    page.get_by_role("option", name=re.compile("^kind")).click()
    page.keyboard.press("Escape")
    choose(form.get_by_label("One step is"), "day")
    form.get_by_label("Holidays").click()
    page.keyboard.type("DE")
    page.get_by_role("option", name=re.compile("Germany")).click()
    page.keyboard.press("Escape")
    form.get_by_role("radio", name=re.compile("^Statistical")).click()
    expect(form.get_by_role("button", name="Croston")).to_have_attribute("aria-pressed", "true")
    form.get_by_role("button", name=re.compile("^Weights, limits")).click()
    choose(form.get_by_label("Several rows in one step"), "Their sum")
    choose(form.get_by_label("Steps without a value"), re.compile("^Zero"))
    form.get_by_role("switch", name="Prediction interval").click()
    expect(check_passed(page)).to_be_visible(timeout=60_000)
    form.get_by_role("tab", name="YAML").click()
    for line in [
        "time: ts",
        "horizon: 7",
        "series: [kind]",
        "every: day",
        "holidays: [DE]",
        "aggregate: sum",
        "missing: zero",
        "interval: null",
    ]:
        expect(form.get_by_text(line)).to_be_visible()

    # What reads the model goes on with its series, and does not score rows.
    add_after(page, "events_forecast_model").click()
    expect(picker.get_by_role("option", name=re.compile("^predict"))).to_have_count(0)
    picker.get_by_role("option", name=re.compile("^forecast")).click()
    expect(edge(page, "events_forecast_model", "forecast_events_forecast_model")).to_have_count(1)
    expect(form.get_by_text("inputs: {model: events_forecast_model}")).to_be_visible()


def test_the_query_builder_adds_steps_from_a_column_and_shows_their_rows(page: Page, branch: str) -> None:
    # The query builder edits a transform: the one that writes the dataset features.
    page.goto(f"/projects/{PROJECT}/edit/join_features?env={branch}")
    page.get_by_role("button", name="Steps for n_events").click()
    page.get_by_role("menuitem", name="Filter rows").click()
    # It starts as n_events > 0, in a row of column, operator and value.
    page.get_by_role("group", name="Condition 1").get_by_role("combobox").last.click()
    page.get_by_placeholder("Search…").fill("30")
    page.get_by_placeholder("Search…").press("Enter")
    expect(page.get_by_text("Step 4 ·")).to_be_visible()
    expect(page.get_by_text(re.compile("^Sample"))).to_be_visible()

    # The text changes by exactly one line.
    page.get_by_role("tab", name="YAML").click()
    expect(page.get_by_text("- join: {with: activity, on: [customer_id], how: left}")).to_be_visible()
    scroll_to_lines(page, "- filter: n_events > 30")


def test_a_join_is_a_node_of_its_own_with_the_form_of_the_step(page: Page, branch: str) -> None:
    open_flow(page, branch)
    form = inspector(page)
    add_after(page, "customers").click()
    page.get_by_role("dialog", name="Add a transform").get_by_role("tab", name="Combine").click()
    page.get_by_role("option", name=re.compile(r"^join\b")).first.click()
    expect(edge(page, "customers", "join_customers")).to_have_count(1)

    # Its second table is an input like any other. Then the form knows which keys fit.
    form.get_by_role("combobox").filter(has_text="Choose a table").click()
    page.get_by_role("option", name=re.compile(r"^activity\b")).first.click()
    expect(edge(page, "activity", "join_customers")).to_have_count(1)
    form.get_by_role("button", name="customer_id", exact=True).click()
    expect(check_passed(page)).to_be_visible()
    form.get_by_role("switch", name="Send the ones from here to a dataset of their own").click()
    expect(edge(page, "join_customers", "customers_unmatched")).to_have_count(1)

    # The full editor shows the rows of each output.
    form.get_by_role("link", name="Open it with its rows").click()
    expect(page.get_by_text(re.compile("^Sample"))).to_be_visible()
    page.get_by_role("radio", name="unmatched").click()
    expect(page.get_by_role("columnheader", name=re.compile("customer_id"))).to_be_visible()


def test_a_filter_sends_the_other_rows_to_a_dataset_of_their_own(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}/edit/join_features?env={branch}")
    page.get_by_role("button", name="Steps for n_events").click()
    page.get_by_role("menuitem", name="Filter rows").click()
    page.get_by_role("switch", name="Send the other rows to a dataset of their own").click()
    expect(page.get_by_text("into the dataset customers_rest")).to_be_visible()
    expect(page.get_by_role("radio", name="rest")).to_be_visible()

    # The canvas shows it as another output of the transform, and deleting it there turns the switch off.
    page.get_by_role("link", name="Done").click()
    expect(edge(page, "join_features", "customers_rest")).to_have_count(1)
    card(page, "customers_rest").click()
    page.keyboard.press("Delete")
    page.get_by_role("alertdialog").get_by_role("button", name="Delete").click()
    expect(card(page, "customers_rest")).to_have_count(0)
    expect(card(page, "join_features")).to_have_count(1)


def test_the_graph_and_the_text_stay_in_step(page: Page, branch: str) -> None:
    open_flow(page, branch)
    page.get_by_role("button", name="YAML", exact=True).click()
    page.locator(".monaco-editor").first.click()
    # To the end of the file. The device of the tests is a Windows one, so the editor waits for Ctrl on a Mac too.
    page.keyboard.press("Control+a")
    page.keyboard.press("ArrowRight")
    page.keyboard.insert_text("\n  twice")
    # Half a line is no valid YAML. The graph stays as it was.
    expect(page.get_by_text(re.compile("Syntax error on line"))).to_be_visible()
    expect(card(page, "features")).to_be_visible()
    # The file ends with its transforms, so this is one more of them. It is written on one line, so that the
    # indentation of the editor plays no part. The dataset that it writes needs no entry.
    page.keyboard.insert_text(": {type: query, inputs: {data: features}, outputs: {data: features_twice}, ops: []}")
    expect(card(page, "twice").locator("[data-role=transform]")).to_be_visible()
    expect(card(page, "features_twice").locator("[data-role=dataset]")).to_be_visible()
    expect(edge(page, "features", "twice")).to_have_count(1)
    expect(edge(page, "twice", "features_twice")).to_have_count(1)


@pytest.mark.usefixtures("churn")
def test_main_is_read_only_and_leads_to_a_branch(page: Page, api: Api) -> None:
    name = "e2e-from-main"
    api.post(f"/projects/{PROJECT}/branches/delete", {"name": name}, check=False)
    open_flow(page, "prod")
    expect(page.get_by_text("main is read-only")).to_be_visible()
    expect(page.get_by_role("button", name="Save")).to_have_count(0)
    page.get_by_role("button", name="Edit on a branch").click()
    page.get_by_label("Name").fill(name)
    page.get_by_role("button", name="Create branch").click()
    expect(page).to_have_url(re.compile(f"env={name}"))
    expect(page.get_by_text("main is read-only")).to_have_count(0)
    api.post(f"/projects/{PROJECT}/branches/delete", {"name": name})


@pytest.mark.usefixtures("churn")
def test_the_toolbar_covers_neither_the_zoom_nor_the_map_whatever_the_window_and_the_text_size(page: Page) -> None:
    def overlap(a: FloatRect, b: FloatRect) -> bool:
        beside = a["x"] >= b["x"] + b["width"] or b["x"] >= a["x"] + a["width"]
        above = a["y"] >= b["y"] + b["height"] or b["y"] >= a["y"] + a["height"]
        return not beside and not above

    page.goto(f"/projects/{PROJECT}?env=prod&node=features&q=customer")
    parts = [
        page.get_by_role("toolbar", name="Canvas"),
        page.get_by_role("search", name="Find on the canvas"),
        # By its label, because a role is not found on a canvas that has no room for these buttons.
        page.get_by_label("Zoom", exact=True),
        page.locator(".react-flow__minimap"),
    ]
    for text_size in ["default", "larger"]:
        look = json.dumps({"textSize": text_size})
        page.evaluate("look => localStorage.setItem('appearance', look)", look)
        page.reload()
        expect(card(page, "features")).to_be_visible()
        # The inspector takes some of each width.
        for width in [1024, 1280, 1360, 1440, 1700]:
            page.set_viewport_size({"width": width, "height": 900})
            boxes = [box for part in parts if (box := part.bounding_box())]
            covered = [pair for pair in combinations(boxes, 2) if overlap(*pair)]
            assert covered == [], f"{width} pixels, {text_size} text"


@pytest.mark.usefixtures("churn")
def test_the_command_bar_finds_datasets_transforms_and_pages_by_their_words(page: Page) -> None:
    open_flow(page, "prod")
    page.keyboard.press("ControlOrMeta+k")
    page.keyboard.type("feat")
    expect(page.get_by_role("option", name=re.compile("^features_binned"))).to_be_visible()
    expect(page.get_by_role("option", name=re.compile("^join_features"))).to_be_visible()
    expect(page.get_by_role("option", name=re.compile("Fit the graph"))).to_have_count(0)
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.type("trigg")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"/triggers\?env=prod"))


def test_a_click_on_a_python_transform_opens_its_code_which_runs_before_it_is_saved(page: Page, branch: str) -> None:
    open_flow(page, branch)
    form = inspector(page)

    # Add one after a dataset. It opens with a function that reads the dataset.
    card(page, "features").click()
    add_button(page).click()
    page.keyboard.type("python")
    page.get_by_role("option", name=re.compile("^python")).click()
    expect(form.get_by_role("tab", name="Code")).to_have_attribute("aria-selected", "true")
    expect(form.get_by_text("def run_features(features: pl.LazyFrame)")).to_be_visible()
    expect(edge(page, "features", "run_features")).to_have_count(1)
    expect(check_passed(page)).to_be_visible()

    # Another dataset on the transform is another argument of the function.
    connect(page, "activity", "run_features")
    card(page, "run_features").click()
    expect(form.get_by_text("activity: pl.LazyFrame")).to_be_visible()

    # The full editor. The error of a line stands below the code, and the code runs only when it is asked to.
    form.get_by_role("link", name="Full editor").click()
    run = page.get_by_role("button", name=re.compile("^Run"))
    # Until then the editor of the inspector is still there, and would take the keys.
    expect(run).to_be_visible()

    def write(result: str) -> None:
        page.locator(".monaco-editor").click()
        page.keyboard.press("Control+a")
        page.keyboard.press("Delete")
        page.keyboard.insert_text(
            "import polars as pl\n\n\n"
            "def busy(features: pl.LazyFrame, activity: pl.LazyFrame) -> pl.LazyFrame:\n"
            f"    return {result}"
        )

    write("features.filtre(pl.col('n_events') > 30)")
    problem = "Line 5: AttributeError: 'LazyFrame' object has no attribute 'filtre'"
    expect(page.get_by_text(problem)).to_be_visible()
    write("features.filter(pl.col('n_events') > 30).select('customer_id', busy=pl.lit(True))")
    expect(page.get_by_text(re.compile(r"^Line \d+:"))).to_have_count(0)
    run.click()
    expect(page.get_by_text(re.compile(r"^Sample · first \d+ rows, 2 columns"))).to_be_visible()

    # It is saved with the flow.
    page.get_by_role("link", name="Done").click()
    save(page)
    page.reload()
    card(page, "run_features").click()
    expect(form.get_by_text("def busy")).to_be_visible()


def test_a_note_a_disabled_transform_and_a_hidden_part_leave_the_rest_of_the_flow_as_it_is(
    page: Page, branch: str
) -> None:
    open_flow(page, branch)

    # A note belongs to the selected node, and is saved when the focus leaves it.
    card(page, "features").click()
    page.keyboard.press("n")
    page.get_by_label("Text of the note").fill("One row per customer")
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Note: One row per customer")).to_be_visible()

    # What comes after a node is hidden and brought back by the number on its card.
    card(page, "features").click()
    page.keyboard.press("]")
    expect(card(page, "rate_by_plan")).to_have_count(0)
    expect(card(page, "customers")).to_be_visible()
    page.get_by_role("button", name=re.compile(r"^Show the \d+ nodes after features$")).click()
    expect(card(page, "rate_by_plan")).to_be_visible()

    # A dataset stands for the transform that writes it. The plan of a build leaves the transform out.
    card(page, "churn_by_plan").click()
    page.keyboard.press("d")
    step = card(page, "rate_by_plan").locator("[data-role=transform]")
    expect(step).to_have_attribute("aria-label", re.compile("Disabled"))
    save(page)
    card(page, "rate_by_plan").click()
    page.keyboard.press("Shift+B")
    row = page.get_by_role("dialog").get_by_role("row", name=re.compile("^rate_by_plan"))
    expect(row).to_contain_text("Keep")
    expect(row).to_contain_text("disabled")


def test_copied_cells_become_a_typed_table_and_a_new_name_for_its_column_goes_along(page: Page, branch: str) -> None:
    open_flow(page, branch)
    paste(page, "plan\tprice\nbasic\t10\npro\t25.5")
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Name", exact=True).fill("prices")
    expect(dialog.get_by_role("button", name="price, row 2: 25.5")).to_be_visible()
    dialog.get_by_role("button", name="Add the table").click()
    expect(card(page, "prices")).to_be_visible()
    # Letters are no shortcuts as long as a dialog is there.
    expect(dialog).to_have_count(0)

    # The transform after it selects every column, so the new name reaches what it writes.
    card(page, "prices").click()
    page.keyboard.press("a")
    page.get_by_role("option", name=re.compile("^sql")).click()
    expect(edge(page, "prices", "query_prices")).to_have_count(1)
    expect(check_passed(page)).to_be_visible()

    card(page, "prices").click()
    page.get_by_role("tab", name="Schema").click()
    page.get_by_role("button", name="price", exact=True).click()
    dialog.get_by_label("New name").fill("monthly_price")
    dialog.get_by_role("button", name=re.compile(r"^Replace \d+ place")).click()
    expect(check_passed(page)).to_be_visible()
    card(page, "prices_queried").click()
    expect(page.get_by_role("cell", name="monthly_price")).to_be_visible()
