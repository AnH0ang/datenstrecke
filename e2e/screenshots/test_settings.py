from playwright.sync_api import Page

from e2e.api import BIKES
from e2e.screenshots.pictures import BRANCH, open_page, shot


def test_connections(page: Page) -> None:
    open_page(page, "/settings/connections")
    shot(page, "connections", page.get_by_role("button", name="Actions for lake"))

    page.get_by_role("button", name="Add connection").click()
    page.get_by_label("Name").fill("raw_events")
    page.get_by_label("Description").fill("Event exports of the web shop")
    page.get_by_label("Bucket").fill("acme-lake/raw")
    page.get_by_label("Region").fill("eu-central-1")
    shot(page, "connection-add", page.get_by_role("dialog"))


def test_parameters(page: Page) -> None:
    open_page(page, "/settings/parameters")
    shot(page, "parameters", page.get_by_role("cell", name="train_start"))


def test_notifications(page: Page) -> None:
    open_page(page, "/settings/notifications", "prod", BIKES)
    shot(page, "notifications", page.get_by_role("button", name="Actions for workshop"))


def test_members(page: Page) -> None:
    open_page(page, "/settings/members")
    shot(page, "members", page.get_by_role("cell", name="admin", exact=True))

    page.get_by_role("button", name="Add member").click()
    shot(page, "member-add", page.get_by_role("dialog"))


def test_branches(page: Page) -> None:
    open_page(page, "/settings/branches")
    shot(page, "branches", page.get_by_role("cell", name=BRANCH))


def test_audit_log(page: Page) -> None:
    open_page(page, "/settings/audit")
    shot(page, "audit-log", page.get_by_role("cell", name="allowed").first)
