"""Files as people have them: with semicolons, decimal commas and umlauts, and a new one each month."""

from io import BytesIO
from uuid import uuid4

import xlsxwriter
from playwright.sync_api import Page, expect

from e2e.api import PROJECT
from e2e.locators import card, drop

SALES = "Umsatzbericht;;\n\nKunde;Datum;Umsatz\nMüller;01.10.2026;1.234,50\nBäcker;02.10.2026;89,90\n"


def canvas(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}?env={branch}&flow=flows/features.yaml")
    expect(card(page, "customers")).to_be_visible()


def fresh(name: str) -> str:
    """A name that no run before this one has uploaded. What is uploaded stays, also without the branch."""
    return f"{name}_{uuid4().hex[:8]}"


def preview(page: Page, name: str) -> None:
    card(page, name).click()
    page.keyboard.press("p")


def test_a_german_export_is_read_without_a_setting(page: Page, branch: str) -> None:
    canvas(page, branch)
    name = fresh("Umsätze")
    drop(page.locator(".react-flow__pane"), f"{name}.csv", SALES.encode("cp1252"))
    expect(page.get_by_text("Read as: Semicolon · 1.234,56 · Windows · header in line 3.")).to_be_visible()
    expect(page.get_by_label("Header in line")).to_have_value("3")
    preview(page, name.replace("Umsätze", "umsaetze"))
    expect(page.get_by_text("Müller")).to_be_visible()
    expect(page.get_by_text("1,234.5", exact=True)).to_be_visible()
    expect(page.get_by_text("2026-10-01")).to_be_visible()

    # Somebody knows better where the table starts.
    page.get_by_role("button", name="Look into the file").click()
    page.get_by_role("button", name="Line 1 names the columns").click()
    page.get_by_role("button", name="Use these settings").click()
    expect(page.get_by_label("Header in line")).to_have_value("1")
    page.get_by_role("button", name="Undo").first.click()
    expect(page.get_by_label("Header in line")).to_have_value("3")


def test_a_table_on_another_sheet_is_found(page: Page, branch: str) -> None:
    content = BytesIO()
    with xlsxwriter.Workbook(content, {"in_memory": True}) as book:
        for month in ("Oktober", "November"):
            sheet = book.add_worksheet(month)
            sheet.write("A1", f"Umsatz im {month}")
            sheet.write_row("A3", ["Kunde", "Umsatz"])
            sheet.write_row("A4", [f"Kunde im {month}", 12.5])
    canvas(page, branch)
    name = fresh("months")
    drop(page.locator(".react-flow__pane"), f"{name}.xlsx", content.getvalue())
    expect(page.get_by_text("This is the sheet Oktober. There are also: November.")).to_be_visible()
    page.get_by_role("button", name="Look into the file").click()
    lines = page.get_by_role("dialog")
    lines.get_by_role("combobox", name="Sheet").click()
    page.get_by_role("option", name="November").click()
    expect(lines.get_by_text("Kunde im November")).to_be_visible()
    lines.get_by_role("button", name="Use these settings").click()
    preview(page, name)
    expect(page.get_by_text("Kunde im November")).to_be_visible()


def test_the_file_of_a_new_month_takes_the_place_of_the_old_one(page: Page, branch: str) -> None:
    name, later = fresh("october"), fresh("november")
    october, november = f"{name}.csv", f"{later}.csv"
    canvas(page, branch)
    drop(page.locator(".react-flow__pane"), october, b"id;region;amount\n1;north;1,5\n")
    expect(page.get_by_text(f"{october} is uploaded and added as a dataset")).to_be_visible()

    # The columns that it has now come from the check.
    expect(page.get_by_text("Check passed")).to_be_visible()

    # On this branch only, which changes the flow.
    drop(card(page, name), november, b"id;area;amount\n2;south;2,5\n")
    asked = page.get_by_role("dialog")
    expect(asked.get_by_role("radio", name="Read the new file on this branch")).to_be_checked()
    asked.get_by_role("button", name="Use the file").click()
    expect(page.get_by_text("Columns that are gone: region. Columns that are new: area.")).to_be_visible()
    expect(page.get_by_label("Path")).to_have_value(november)

    # The same name again is the next version of the file, wherever it lands.
    drop(page.locator(".react-flow__pane"), november, b"id;area;amount\n3;west;3,5\n")
    expect(asked.get_by_role("radio", name=f"Replace {november}")).to_be_checked()
    asked.get_by_role("button", name="Use the file").click()
    expect(page.get_by_text(f"{november} is replaced")).to_be_visible()
    preview(page, name)
    expect(page.get_by_text("west")).to_be_visible()
