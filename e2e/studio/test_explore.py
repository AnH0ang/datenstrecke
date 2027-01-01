import re
from urllib.parse import quote

from playwright.sync_api import Browser, BrowserContext, Page, expect

from e2e.api import EMAIL, PASSWORD, PROJECT
from e2e.locators import choose


def dataset(name: str, env: str, tab: str = "overview") -> str:
    return f"/projects/{PROJECT}/datasets/{name}?env={env}&tab={tab}"


def write(page: Page, text: str) -> None:
    """Puts a text into the editor on the page of queries."""
    page.locator(".monaco-editor").first.click()
    # The browser of the tests says that it runs on Windows, so the editor takes the keys of Windows.
    page.keyboard.press("Control+a")
    page.keyboard.insert_text(text)


def test_profile_a_file_filter_its_rows_and_draw_them(page: Page, branch: str) -> None:
    # A file that is read in place has no snapshot. Its statistics are computed on request.
    page.goto(dataset("customers", branch))
    page.get_by_role("button", name="Compute statistics").click()
    page.get_by_role("button", name="plan", exact=True).click()
    profile = page.get_by_role("dialog")
    expect(profile.get_by_text("Most frequent values")).to_be_visible()

    # A frequent value leads to its rows, and another filter narrows them down.
    profile.get_by_role("button", name=re.compile("^pro")).click()
    expect(page.get_by_text(re.compile("^Rows 1 to .* that fit the filter$"))).to_be_visible()
    expect(page.get_by_label("Value")).to_have_value("pro")
    page.get_by_role("button", name="Add a filter").click()
    page.get_by_label("Value").last.fill("7")
    page.keyboard.press("Enter")
    expect(page.get_by_text(re.compile("that fit the filters$"))).to_be_visible()

    # The filters stay for the charts, and the chart is a part of the address.
    page.get_by_role("tab", name="Charts").click()
    page.get_by_role("button", name="Remove the filter").last.click()
    page.get_by_role("radio", name="Bars").click()
    choose(page.get_by_label("Axis", exact=True), re.compile("^country"))
    expect(page.get_by_text("Number of rows for each country")).to_be_visible()
    page.reload()
    expect(page.get_by_text("Number of rows for each country")).to_be_visible()


def test_the_filtered_list_of_datasets_stays_in_the_address(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}/datasets?env={branch}")
    # As fast as nobody types.
    page.get_by_label("Search datasets").press_sequentially("churn_by_plan")
    page.get_by_role("radio", name="Failing checks").click()
    expect(page.get_by_text("Nothing matches")).to_be_visible()
    expect(page).to_have_url(re.compile("q=churn_by_plan"))
    expect(page).to_have_url(re.compile("state=failing"))
    page.get_by_role("radio", name="All", exact=True).click()
    page.reload()
    expect(page.get_by_label("Search datasets")).to_have_value("churn_by_plan")
    page.get_by_role("link", name="churn_by_plan", exact=True).click()
    expect(page.get_by_role("heading", level=1, name="churn_by_plan")).to_be_visible()
    page.go_back()
    expect(page.get_by_label("Search datasets")).to_have_value("churn_by_plan")
    # The link of the sidebar leads to the whole list again.
    page.get_by_role("link", name="Datasets", exact=True).first.click()
    expect(page.get_by_label("Search datasets")).to_have_value("")
    expect(page.get_by_role("link", name="customers", exact=True)).to_be_visible()


def test_page_through_the_rows_and_sort_all_of_them(page: Page, branch: str) -> None:
    first_page = page.get_by_text(re.compile("^Rows 1 to 1,000 of"))
    page.goto(dataset("customers", branch, "data"))
    expect(first_page).to_be_visible()
    page.get_by_role("button", name="Next rows").click()
    expect(page.get_by_text(re.compile("^Rows 1,001 to"))).to_be_visible()
    # Another order starts on its first page. The second click turns it around.
    page.get_by_role("button", name=re.compile("^customer_id")).click()
    expect(first_page).to_be_visible()
    page.get_by_role("button", name=re.compile("^customer_id")).click()
    expect(page.locator("tbody td").first).to_have_text("5,000")


def test_copy_cells_and_rows_as_a_table(page: Page, context: BrowserContext, branch: str) -> None:
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(dataset("customers", branch, "data"))
    table = page.get_by_role("grid", name="Rows")
    selected = page.get_by_text(re.compile(r"^\d+ rows?, \d+ columns?$"))

    def copied() -> list[list[str]]:
        return [line.split("\t") for line in page.evaluate("navigator.clipboard.readText()").split("\n")]

    # With the mouse from one cell to another, and without a header.
    cells = table.get_by_role("row", name=re.compile("^2 ")).get_by_role("gridcell")
    cells.first.hover()
    page.mouse.down()
    table.get_by_role("row", name=re.compile("^4 ")).get_by_role("gridcell").nth(1).hover()
    page.mouse.up()
    expect(selected).to_have_text("3 rows, 2 columns")
    page.keyboard.press("ControlOrMeta+c")
    expect(page.get_by_text("6 cells copied")).to_be_visible()
    assert [len(row) for row in copied()] == [2, 2, 2]
    assert copied()[0] == cells.all_inner_texts()[:2]

    # With the keyboard, two whole rows and the names of their columns.
    page.keyboard.press("Escape")
    page.keyboard.press("Shift+ArrowUp")
    page.keyboard.press("Shift+Space")
    width = table.get_by_role("columnheader").count()
    expect(selected).to_have_text(f"2 rows, {width} columns")
    page.get_by_role("button", name="Copy with header").click()
    expect(page.get_by_text(f"{2 * width} cells copied")).to_be_visible()
    assert len(copied()) == 3
    assert copied()[0][0] == "customer_id"


def test_see_what_goes_with_a_target(page: Page, branch: str) -> None:
    page.goto(dataset("customers", branch, "correlations"))
    # The training step further down says what is predicted.
    expect(page.get_by_role("combobox").filter(has_text="churned")).to_be_visible()
    page.get_by_role("button", name="Chart of plan").click()
    expect(page.get_by_text("Number of rows for each plan, by churned")).to_be_visible()


def test_query_all_datasets_and_read_no_file(page: Page, branch: str) -> None:
    page.goto(dataset("customers", branch))
    # The first link with this name is the one of the sidebar.
    page.get_by_role("link", name="Query", exact=True).nth(1).click()
    page.get_by_role("button", name=re.compile("^Run")).click()
    expect(page.get_by_text("100 rows")).to_be_visible()

    write(page, "SELECT plan, COUNT(*) AS customers FROM customers GROUP BY plan")
    page.keyboard.press("ControlOrMeta+Enter")
    expect(page.get_by_text("3 rows")).to_be_visible()
    page.get_by_role("radio", name="Chart").click()
    expect(page.get_by_text("Sum of customers for each plan")).to_be_visible()

    write(page, "SELECT * FROM read_csv('/etc/passwd')")
    page.keyboard.press("ControlOrMeta+Enter")
    expect(page.get_by_text("A query reads datasets by their names, and no files")).to_be_visible()


def test_a_link_opens_a_query_after_the_sign_in_and_runs_nothing(
    page: Page, context: BrowserContext, browser: Browser, base_url: str, branch: str
) -> None:
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(f"/projects/{PROJECT}/query?env={branch}")
    write(page, "SELECT plan, COUNT(*) AS customers FROM customers GROUP BY plan")
    page.get_by_role("button", name="Copy link").click()
    expect(page.get_by_text("Link copied")).to_be_visible()
    link = page.evaluate("navigator.clipboard.readText()")
    assert "SELECT" not in link

    with browser.new_context(base_url=base_url, storage_state={"cookies": [], "origins": []}) as other:
        visitor, asked = other.new_page(), []
        visitor.on("request", lambda request: asked.append(request.url))
        visitor.goto(link)
        visitor.get_by_label("E-mail").fill(EMAIL)
        visitor.get_by_label("Password").fill(PASSWORD)
        visitor.get_by_role("button", name="Sign in", exact=True).click()
        expect(visitor.get_by_text("This query came with a link.")).to_be_visible()
        expect(visitor.locator(".monaco-editor").first).to_contain_text("GROUP BY plan")
        # Nothing ran, and no address that went to the server held the query.
        assert not [url for url in asked if re.search(r"/api/v1/.*/query\?|q(=|%3D)", url)]
        visitor.get_by_role("button", name=re.compile("^Run")).click()
        expect(visitor.get_by_text("3 rows")).to_be_visible()


def test_download_a_snapshot_in_every_format(page: Page, branch: str) -> None:
    page.goto(dataset("features", branch))
    files = {"Parquet": "parquet", "CSV For": "csv", "CSV for Excel": "csv", "Excel": "xlsx"}
    for title, ending in files.items():
        page.get_by_role("button", name="Export", exact=True).click()
        with page.expect_download() as download:
            page.get_by_role("menuitem", name=re.compile(f"^{title}")).click()
        assert download.value.suggested_filename == f"features.{ending}"


def test_put_a_chart_and_a_query_on_a_report_and_arrange_it(page: Page, branch: str) -> None:
    add = page.get_by_role("dialog").get_by_role("button", name="Add", exact=True)
    page.goto(dataset("customers", branch, "charts"))
    page.get_by_role("radio", name="Key figure").click()
    page.get_by_role("button", name="Add to report").click()
    choose(page.get_by_role("combobox", name="Report"), "New report")
    page.get_by_label("Title of the report").fill("Customers at a glance")
    page.get_by_label("Title of the chart").fill("All customers")
    add.click()
    expect(page.get_by_text("Added to Customers at a glance")).to_be_visible()

    query = "SELECT plan, COUNT(*) AS customers FROM customers GROUP BY plan ORDER BY plan"
    page.goto(f"/projects/{PROJECT}/query?env={branch}&query={quote(query)}")
    page.get_by_role("button", name=re.compile("^Run")).click()
    expect(page.get_by_text("3 rows")).to_be_visible()
    page.get_by_role("button", name="Download").click()
    with page.expect_download() as download:
        page.get_by_role("menuitem", name=re.compile("^CSV for Excel")).click()
    assert download.value.suggested_filename == "result.csv"
    assert download.value.path().read_text(encoding="utf-8-sig").splitlines()[0] == "plan;customers"
    page.get_by_role("button", name="Add to report").click()
    page.get_by_label("Title of the table").fill("By plan")
    add.click()
    page.get_by_role("button", name="Open", exact=True).click()
    expect(page.get_by_text("5,000")).to_be_visible()
    expect(page.get_by_role("cell", name="pro")).to_be_visible()

    # The table takes the whole row, and then the keyboard puts it above the figure.
    page.get_by_role("button", name="Edit", exact=True).click()
    page.get_by_role("button", name="More for By plan").click()
    page.get_by_role("menuitem", name="Whole row").click()
    page.get_by_role("button", name="Move By plan", exact=True).focus()
    page.keyboard.press("ArrowUp")
    expect(page.get_by_text(re.compile("Column 1, row 1, 12 columns wide"))).to_be_attached()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text(f"Saved to {branch}")).to_be_visible()
    page.reload()
    expect(page.locator("main").get_by_role("heading", level=2)).to_have_text(["By plan", "All customers"])
