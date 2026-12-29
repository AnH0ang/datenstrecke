import re

from playwright.sync_api import BrowserContext, Page

from e2e.locators import add_button, card
from e2e.screenshots.pictures import open_page, shot

CODE = '''\
import polars as pl


def run_features(features: pl.LazyFrame) -> pl.LazyFrame:
    """The customers who spend most, by plan."""
    rank = pl.col("spend").rank("ordinal", descending=True).over("plan")
    return (
        features.with_columns(rank=rank)
        .filter(pl.col("rank") <= 3)
        .select("plan", "rank", "customer_id", "country", "spend", "n_events")
        .sort("plan", "rank")
    )
'''


def test_python_editor(page: Page, context: BrowserContext) -> None:
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    open_page(page, "")
    card(page, "features").click()
    add_button(page).click()
    page.keyboard.type("python")
    page.get_by_role("option", name=re.compile("^python")).click()
    page.get_by_role("link", name="Full editor").click()
    run = page.get_by_role("button", name=re.compile("^Run"))
    run.wait_for()
    # Pasted, because the editor indents lines that are typed.
    page.evaluate("code => navigator.clipboard.writeText(code)", CODE)
    page.locator(".view-lines").click()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.press("ControlOrMeta+v")
    run.click()
    # The columns of the input come from the check.
    page.get_by_role("listitem").filter(has_text="days_since_seen").wait_for()
    shot(page, "python-editor", page.get_by_role("gridcell", name="basic").first)
