import re

import pytest
from playwright.sync_api import Locator, Page, expect
from ruamel.yaml import YAML

from e2e.api import PROJECT, Api
from e2e.locators import choose

REPORT = """\
title: Plans
items:
  - type: table
    title: By plan
    query: SELECT plan, COUNT(*) AS customers FROM customers GROUP BY plan ORDER BY plan
    rows: 2
"""


@pytest.fixture
def report(api: Api, branch: str) -> str:
    """The address of a report with two of the three plans."""
    file = {"path": "reports/plans.yaml", "content": REPORT, "base_hash": None}
    api.post(f"{api.project}/commits", {"branch": branch, "message": "Add a report", "files": [file]})
    return f"/projects/{PROJECT}/reports/plans?env={branch}"


@pytest.fixture
def tiles(api: Api, branch: str) -> str:
    """The address of a report with three key figures in a row, and a table below them."""
    figure = "  - {type: chart, title: %s, dataset: customers, kind: figure, width: third}\n"
    items = "".join(figure % name for name in ("One", "Two", "Three"))
    table = "  - {type: table, title: All, dataset: customers, rows: 3, width: full}\n"
    file = {"path": "reports/tiles.yaml", "content": f"title: Tiles\nitems:\n{items}{table}", "base_hash": None}
    api.post(f"{api.project}/commits", {"branch": branch, "message": "Add a report", "files": [file]})
    return f"/projects/{PROJECT}/reports/tiles?env={branch}"


def edit(page: Page, address: str) -> None:
    page.goto(address)
    page.get_by_role("button", name="Edit", exact=True).click()
    expect(page.get_by_role("textbox", name="Title of the report")).to_be_visible()


def save(page: Page, branch: str) -> None:
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text(f"Saved to {branch}")).to_be_visible()
    expect(page.get_by_role("button", name="Edit", exact=True)).to_be_visible()


def tile(page: Page, name: str) -> Locator:
    """A tile while the report is edited. Its tools are named after it."""
    return page.locator("[data-tile]").filter(has=page.get_by_role("toolbar", name=f"Tools of {name}", exact=True))


def drag(page: Page, start: tuple[float, float], by: tuple[float, float]) -> None:
    page.mouse.move(*start)
    page.mouse.down()
    # The first pixels only tell a drag from a click.
    page.mouse.move(start[0] + 5, start[1] + 5)
    page.mouse.move(start[0] + by[0], start[1] + by[1], steps=10)
    page.mouse.up()


def middle(place: Locator) -> tuple[float, float]:
    box = place.bounding_box()
    assert box
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def corner(place: Locator) -> tuple[float, float]:
    box = place.bounding_box()
    assert box
    return box["x"] + box["width"] - 4, box["y"] + box["height"] - 4


def places(api: Api, branch: str, report: str = "tiles") -> dict[str, dict[str, int]]:
    content = api.get(f"{api.project}/files/reports/{report}.yaml", ref=branch)["content"]
    return {item["title"]: item.get("place") for item in YAML(typ="safe").load(content)["items"]}


def test_tiles_are_dragged_and_resized(page: Page, api: Api, tiles: str, branch: str) -> None:
    edit(page, tiles)
    undo = page.get_by_role("button", name="Undo")
    expect(undo).to_be_disabled()

    # The first tile goes past the second one, and they trade places.
    start, target = middle(tile(page, "One")), middle(tile(page, "Two"))
    drag(page, start, (target[0] - start[0], 10))
    expect(undo).to_be_enabled()
    # Two rows higher, which moves what is below it.
    drag(page, corner(tile(page, "Three")), (0, 80))
    # Its grip takes a tile as well, which is the only way for a finger.
    tile(page, "One").hover()
    start, target = middle(page.get_by_role("button", name="Move One", exact=True)), middle(tile(page, "Three"))
    drag(page, start, (target[0] - start[0] + 100, 10))
    save(page, branch)
    found = places(api, branch)
    assert (found["Two"]["x"], found["Three"]["x"], found["One"]["x"]) == (0, 4, 8)
    assert (found["Three"]["height"], found["All"]["y"]) == (found["One"]["height"] + 2, found["Three"]["height"])


def test_every_change_can_be_taken_back(page: Page, tiles: str) -> None:
    edit(page, tiles)
    title = tile(page, "One").get_by_role("textbox", name="Title")
    title.fill("First")
    page.get_by_role("button", name="Remove Two", exact=True).click()
    expect(page.locator("[data-tile]")).to_have_count(3)
    page.keyboard.press("ControlOrMeta+z")
    expect(page.locator("[data-tile]")).to_have_count(4)
    page.keyboard.press("ControlOrMeta+z")
    expect(tile(page, "One")).to_be_visible()
    page.keyboard.press("ControlOrMeta+Shift+z")
    expect(tile(page, "First")).to_be_visible()

    # Nobody loses work by one click.
    page.get_by_role("button", name="Cancel").click()
    page.get_by_role("alertdialog").get_by_role("button", name="Discard").click()
    expect(page.get_by_role("heading", name="One", exact=True)).to_be_visible()


def test_the_keyboard_moves_a_tile(page: Page, api: Api, tiles: str, branch: str) -> None:
    edit(page, tiles)
    grip = page.get_by_role("button", name="Move All", exact=True)
    grip.focus()
    page.keyboard.press("ArrowUp")
    page.keyboard.press("Shift+ArrowDown")
    expect(page.get_by_text(re.compile("Column 1, row 1, 12 columns wide"))).to_be_attached()
    expect(grip).to_be_focused()
    save(page, branch)
    found = places(api, branch)
    assert found["All"]["y"] == 0
    assert found["One"]["y"] == found["All"]["height"]


def test_a_report_is_made_in_one_place(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}/reports?env={branch}")
    page.get_by_role("button", name="New report").click()
    page.get_by_label("Title").fill("Made here")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Key figure").click()
    dialog = page.get_by_role("dialog", name="Add a key figure")
    choose(dialog.get_by_role("combobox", name="Dataset"), re.compile("^customers"))
    expect(dialog.get_by_text("5,000", exact=True)).to_be_visible()
    dialog.get_by_role("button", name="Add to the report").click()

    page.get_by_role("button", name="Add", exact=True).click()
    page.get_by_role("menuitem", name="Text").click()
    page.get_by_role("textbox", name="Text", exact=True).fill("Call **them** first")
    # Numbers show before anything is saved.
    expect(tile(page, "Number of rows").get_by_text("5,000", exact=True)).to_be_visible()
    save(page, branch)
    expect(page.get_by_text("5,000", exact=True)).to_be_visible()
    expect(page.locator("strong", has_text="them")).to_be_visible()


def test_readers_filter_a_report(page: Page, tiles: str, branch: str) -> None:
    edit(page, tiles)
    page.get_by_role("button", name="Add", exact=True).click()
    page.get_by_role("menuitem", name="Filter for readers").click()
    choose(page.get_by_role("combobox", name="Column"), re.compile("^plan"))
    page.keyboard.press("Escape")
    save(page, branch)
    first = page.get_by_role("heading", name="One").locator("xpath=ancestor::*[@data-slot='card']")
    expect(first.get_by_text("5,000", exact=True)).to_be_visible()
    page.get_by_role("group", name="Filters", exact=True).get_by_role("button", name="plan").click()
    page.get_by_role("option", name="pro").click()
    expect(first.get_by_text("5,000", exact=True)).to_be_hidden()
    # A link shows the same numbers.
    page.reload()
    expect(page.get_by_role("button", name="plan: pro")).to_be_visible()
    page.get_by_role("button", name="Clear").click()
    expect(first.get_by_text("5,000", exact=True)).to_be_visible()


def test_a_table_gets_totals_shares_and_colors(page: Page, report: str, branch: str) -> None:
    edit(page, report)
    page.get_by_role("button", name="Edit By plan").click()
    dialog = page.get_by_role("dialog", name="Edit the table")
    table = dialog.get_by_role("table", name="By plan")
    expect(table.get_by_role("row")).to_have_count(3)
    dialog.get_by_role("button", name="Add a color").click()
    choose(dialog.get_by_label("When color 1 counts"), "At least")
    dialog.get_by_label("Value of color 1").fill("1")
    choose(dialog.get_by_label("Color 1", exact=True), "Red")
    expect(table.get_by_role("cell").nth(1)).to_have_css("background-color", "rgb(255, 116, 102)")

    # Totals are taken of all rows, which only the server has.
    dialog.get_by_role("button", name="Add a total").click()
    choose(dialog.get_by_label("Subtotals for each"), "plan")
    expect(table.get_by_role("row", name="Total", exact=True)).to_contain_text("5,000")
    dialog.get_by_role("button", name="Apply").click()
    save(page, branch)
    table = page.get_by_role("table", name="By plan")
    expect(table.get_by_role("row", name="Total", exact=True)).to_contain_text("5,000")
    expect(table.get_by_role("row", name="Total of")).to_have_count(2)
    expect(page.get_by_text("2 of 3 rows · totals count all of them")).to_be_visible()


def test_a_report_fills_the_screen_and_gives_it_back(page: Page, report: str) -> None:
    page.goto(report)
    expect(page.get_by_role("table", name="By plan")).to_be_visible()
    sidebar = page.get_by_role("link", name="Datasets", exact=True)
    expect(sidebar).to_be_visible()
    page.keyboard.press("f")
    expect(page).to_have_url(re.compile("full=true"))
    expect(sidebar).to_be_hidden()
    expect(page.get_by_role("button", name="Edit")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(sidebar).to_be_visible()

    # A screen on the wall opens the address.
    page.goto(f"{report}&full=true")
    expect(page.get_by_role("heading", name="Plans")).to_be_visible()
    expect(sidebar).to_be_hidden()
    page.get_by_role("button", name="Leave full screen").click()
    expect(sidebar).to_be_visible()
