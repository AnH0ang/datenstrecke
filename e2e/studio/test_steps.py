import re

from playwright.sync_api import BrowserContext, Locator, Page, expect

from e2e.api import PROJECT
from e2e.locators import scroll_to_lines


def titles(page: Page) -> Locator:
    """The steps of the query builder in their order, by their titles."""
    return page.locator("[data-step] span.font-bold")


def step(page: Page, title: str) -> Locator:
    return page.locator("[data-step]", has_text=title)


def rows(page: Page) -> Locator:
    return page.get_by_role("grid", name="Rows")


def move_down(page: Page, grip: str, place: str) -> None:
    """Moves the row of a list one place down, as somebody without a mouse does."""
    page.get_by_role("button", name=grip).focus()
    page.keyboard.press("Space")
    expect(page.get_by_text(re.compile("^Picked up from"))).to_be_attached()
    # The list measures its rows now. Nobody is as fast as a test.
    page.wait_for_timeout(200)
    page.keyboard.press("ArrowDown")
    expect(page.get_by_text(f"Moved to {place}")).to_be_attached()
    page.keyboard.press("Space")


def open_builder(page: Page, env: str, transform: str = "join_features") -> None:
    page.goto(f"/projects/{PROJECT}/edit/{transform}?env={env}")
    expect(page.get_by_text(re.compile("^Sample ·"))).to_be_visible()


def test_a_step_is_disabled_commented_coloured_and_grouped(page: Page, branch: str) -> None:
    open_builder(page, branch)
    email = rows(page).get_by_role("columnheader", name=re.compile("^email"))
    expect(email).to_have_count(0)

    # Without the step that drops it, the column is back.
    page.get_by_role("switch", name="Use this step").click()
    expect(email).to_be_visible()
    expect(step(page, "Drop columns")).to_contain_text("disabled")
    page.get_by_role("textbox", name="Comment").fill("Nobody may see an address.")
    page.get_by_role("textbox", name="Comment").blur()
    expect(step(page, "Drop columns")).to_contain_text("Nobody may see an address.")

    # Two steps are picked, get a colour and a group, and the group folds.
    page.get_by_role("checkbox", name="Pick step 2").click()
    step(page, "Drop columns").click(modifiers=["Shift"])
    expect(page.get_by_text("2 steps picked")).to_be_visible()
    page.get_by_role("button", name="More for the picked steps").click()
    page.get_by_role("menuitem", name="Colour green").click()
    page.get_by_role("button", name="More for the picked steps").click()
    page.get_by_role("menuitem", name="Group…").click()
    page.get_by_label("Name").fill("tidy up")
    page.get_by_role("dialog").get_by_role("button", name="Group").click()
    expect(page.get_by_role("region", name="Group tidy up").locator("[data-step]")).to_have_count(2)
    page.get_by_role("button", name="Collapse tidy up").click()
    expect(titles(page)).to_have_text(["Join"])

    page.get_by_role("tab", name="YAML").click()
    scroll_to_lines(page, "enabled: false", "comment: Nobody may see an address.", "color: green", "group: tidy up")


def test_steps_are_dragged_moved_with_the_keyboard_duplicated_and_taken_back(page: Page, branch: str) -> None:
    open_builder(page, branch)
    expect(titles(page)).to_have_text(["Join", "Add columns", "Drop columns"])

    start = step(page, "Drop columns").bounding_box()
    end = step(page, "Add columns").bounding_box()
    assert start
    assert end
    page.mouse.move(start["x"] + 40, start["y"] + 20)
    page.mouse.down()
    page.mouse.move(start["x"] + 40, start["y"], steps=5)
    page.mouse.move(end["x"] + 40, end["y"] + 10, steps=10)
    page.mouse.up()
    expect(titles(page)).to_have_text(["Join", "Drop columns", "Add columns"])
    expect(page).to_have_url(re.compile("step=1"))

    move_down(page, "Move step 2", "place 3 of 3")
    expect(titles(page)).to_have_text(["Join", "Add columns", "Drop columns"])

    step(page, "Add columns").click()
    page.keyboard.press("ControlOrMeta+d")
    expect(titles(page)).to_have_text(["Join", "Add columns", "Add columns", "Drop columns"])
    page.keyboard.press("Delete")
    expect(titles(page)).to_have_text(["Join", "Add columns", "Drop columns"])
    page.keyboard.press("ControlOrMeta+z")
    expect(titles(page)).to_have_count(4)


def test_steps_are_copied_to_another_transform_with_the_dataset_that_they_join(
    page: Page, context: BrowserContext, branch: str
) -> None:
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    copied = page.get_by_text(re.compile("1 step copied"))
    open_builder(page, branch)
    step(page, "Join").click(button="right")
    # Letting go of the button chooses nothing yet.
    expect(page.get_by_role("menuitem", name="Copy")).to_be_visible()
    expect(copied).to_have_count(0)
    page.get_by_role("menuitem", name="Copy").click()
    expect(copied).to_be_visible()

    open_builder(page, branch, "summarize_activity")
    expect(titles(page)).to_have_text(["Filter rows", "Group and aggregate"])
    # A transform cannot read what is made from its own result, so the check says that. The step and its input are
    # there.
    page.get_by_role("button", name="Paste").click()
    expect(titles(page)).to_have_text(["Filter rows", "Group and aggregate", "Join"])
    expect(page.get_by_role("combobox", name="Join with")).to_have_text("activity")


def test_a_value_and_a_suggestion_each_start_a_step(page: Page, branch: str) -> None:
    open_builder(page, branch)
    rows(page).get_by_role("gridcell", name="basic", exact=True).first.click()
    page.get_by_role("menuitem", name=re.compile("^Keep rows with this value")).click()
    expect(step(page, "Filter rows")).to_contain_text("plan = 'basic'")
    expect(page.get_by_role("combobox", name="Value")).to_have_text("basic")
    expect(rows(page).get_by_role("gridcell", name="pro", exact=True)).to_have_count(0)

    # The summary of the new rows finds that the column has one value left, and offers to drop it.
    page.get_by_role("button", name=re.compile(r"^Steps for plan, \d suggested")).click()
    page.get_by_role("menuitem", name=re.compile("^Drop the column Every row has the same value")).click()
    expect(rows(page).get_by_role("columnheader", name=re.compile("^plan"))).to_have_count(0)
    expect(titles(page)).to_have_text(["Join", "Add columns", "Drop columns", "Filter rows", "Drop columns"])


def test_the_rows_are_looked_at_in_another_way_without_a_change_of_the_steps(page: Page, branch: str) -> None:
    open_builder(page, branch)
    heads = rows(page).get_by_role("columnheader")
    expect(heads.first).to_contain_text("unique")
    page.get_by_role("button", name=re.compile("^Columns")).click()
    page.get_by_role("checkbox", name=re.compile("^customer_id")).click()
    move_down(page, "Move plan", "place 3 of 9")
    page.keyboard.press("Escape")
    expect(heads.nth(0)).to_contain_text("country")
    expect(heads.nth(1)).to_contain_text("plan")
    page.get_by_role("textbox", name="Find in these rows").fill("basic")
    expect(page.get_by_text(re.compile(r"^\d+ of these 1,000 rows hold “basic”"))).to_be_visible()
    expect(rows(page).get_by_role("gridcell", name="pro", exact=True)).to_have_count(0)

    # Only customers of one plan are read. The sample stays with the transform in this browser.
    sampled = page.get_by_text(re.compile("rows where plan = 'pro'$"))
    page.get_by_role("textbox", name="Find in these rows").fill("")
    page.get_by_role("button", name="Sample: first rows").click()
    page.get_by_role("radio", name=re.compile("^Rows that fit")).click()
    page.get_by_role("textbox", name="Condition").fill("plan = 'pro'")
    page.get_by_role("button", name="Use this sample").click()
    expect(sampled).to_be_visible()
    expect(rows(page).get_by_role("gridcell", name="basic", exact=True)).to_have_count(0)
    page.reload()
    expect(sampled).to_be_visible()
    expect(titles(page)).to_have_text(["Join", "Add columns", "Drop columns"])


def test_every_step_has_a_form(page: Page, branch: str) -> None:
    open_builder(page, branch)
    add = page.get_by_role("button", name="Add a step")
    options = page.get_by_role("dialog").get_by_role("option")
    add.click()
    expect(options.first).to_be_visible()
    count = options.count()
    assert count > 40
    page.keyboard.press("Escape")
    # Beside the comment and the switch, there is something to fill in. No step is left to the YAML.
    controls = page.locator("#form").locator("input, textarea, button")
    own = controls.and_(page.locator(':not([aria-label="Comment"], [aria-label="Use this step"])'))
    for index in range(count):
        add.click()
        name = options.nth(index).inner_text().split("\n")[0]
        options.nth(index).click()
        expect(page.get_by_role("heading", level=1, name=name, exact=True)).to_be_visible()
        expect(own.first, f"{name} has no form").to_be_visible()
        expect(page.get_by_text(re.compile("^Edit the step .* as YAML")), f"{name} has no form").to_have_count(0)
        # Keys go to the menu as long as it is there.
        expect(page.get_by_role("dialog")).to_have_count(0)
        page.keyboard.press("ControlOrMeta+z")
        expect(titles(page)).to_have_count(3)


def test_a_condition_has_groups_and_dates_that_count_back_from_the_run(page: Page, branch: str) -> None:
    open_builder(page, branch, "summarize_activity")
    step(page, "Filter rows").click()
    page.get_by_role("button", name="Write an expression instead").click()
    text = page.get_by_role("textbox", name="Condition")
    text.fill("kind = 'purchase'")
    page.get_by_role("button", name="Edit it in rows instead").click()

    # A group starts with the other word than the rows around it.
    page.get_by_role("button", name="Add a group").click()
    for row, control, option in [
        ("2.1", "Column", "^ts "),
        ("2.1", "Operator", "^is in the last"),
        ("2.2", "Column", "^amount "),
        ("2.2", "Operator", "^is empty"),
    ]:
        condition = page.get_by_role("group", name=f"Condition {row}", exact=True)
        condition.get_by_role("combobox", name=control).click()
        page.get_by_role("option", name=re.compile(option)).click()
    expect(page.get_by_text("The time counts back from the date of the run")).to_be_visible()
    page.get_by_role("button", name="Write an expression instead").click()
    expect(text).to_have_value(
        "kind = 'purchase' AND (CAST(ts AS DATE) > ${run.date} - INTERVAL '3 months' "
        "AND CAST(ts AS DATE) <= ${run.date} OR amount IS NULL)"
    )
    expect(page.get_by_text(re.compile("^Sample ·"))).to_be_visible()


def test_the_help_of_an_expression_writes_a_function_at_the_cursor(page: Page, branch: str) -> None:
    open_builder(page, branch)
    page.get_by_role("button", name="Add a step").click()
    page.get_by_role("option", name=re.compile("^Filter rows")).click()
    page.get_by_role("button", name="Write an expression instead").click()
    page.get_by_role("button", name="Functions with examples").click()
    page.get_by_placeholder("What do you want to compute?").fill("largest value of a row")
    expect(page.get_by_role("option", name=re.compile(r"GREATEST\(-5, 0\) → 0"))).to_be_visible()
    page.keyboard.press("Enter")
    condition = page.get_by_role("textbox", name="Condition")
    expect(condition).to_have_value("GREATEST(, 0)")
    condition.press_sequentially("spend")
    page.keyboard.press("Escape")
    expect(condition).to_have_value("GREATEST(spend, 0)")
