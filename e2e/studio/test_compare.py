import re

from playwright.sync_api import Page, expect

from e2e.api import PROJECT, Api


def test_compare_two_snapshots_open_the_older_one_and_follow_a_column(page: Page, api: Api, branch: str) -> None:
    api.build(branch, "features")
    # Without a purchase, somebody counts as if they had one.
    counted = "n_purchases: COALESCE(n_purchases, 0)"
    api.edit(branch, "flows/features.yaml", counted, "n_purchases: GREATEST(n_purchases, 1)")
    api.build(branch, "features")

    page.goto(f"/projects/{PROJECT}/datasets/features?env={branch}&tab=history")
    page.get_by_role("button", name="Compare", exact=True).last.click()
    sheet = page.get_by_role("dialog")
    # The check of the dataset says what names a row.
    expect(sheet.get_by_role("button", name="Columns that name a row")).to_have_text("customer_id")
    expect(sheet.get_by_role("button", name=re.compile("^Added 0"))).to_be_disabled()
    sheet.get_by_role("button", name="n_purchases", exact=True).click()
    expect(sheet.get_by_role("cell", name="0 now 1").first).to_be_visible()
    page.keyboard.press("Escape")

    # The older one has its own rows, and the address leads to it.
    older = page.get_by_text("You see the snapshot of")
    page.get_by_role("button", name="Open", exact=True).last.click()
    expect(older).to_be_visible()
    page.get_by_role("tab", name="Data").click()
    expect(page.get_by_text(re.compile("^Rows 1 to 1,000 of 5,000$"))).to_be_visible()
    page.reload()
    page.get_by_role("button", name="Show the current one").click()
    expect(older).to_be_hidden()

    # From the profile of a column to where it comes from.
    page.get_by_role("tab", name="Overview").click()
    page.get_by_role("button", name="spend", exact=True).click()
    page.get_by_role("dialog").get_by_role("button", name="Lineage").click()
    page.get_by_role("link", name="events.amount").click()
    expect(page.get_by_role("heading", level=1, name="events")).to_be_visible()
    expect(page.get_by_role("combobox", name="Column to follow")).to_have_text("amount")
    expect(page.get_by_role("link", name="features.spend")).to_be_visible()
