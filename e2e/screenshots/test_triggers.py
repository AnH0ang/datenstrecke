from playwright.sync_api import Locator, Page, expect

from e2e.api import BIKES
from e2e.screenshots.pictures import open_page, shot

TRIGGERS = ["nightly_forecast", "weekly_workshop", "monthly_retrain", "new_reports", "repair_times"]


def test_triggers(page: Page) -> None:
    def active(name: str) -> Locator:
        return page.get_by_role("switch", name=f"{name} is active")

    open_page(page, "/triggers", "prod", BIKES)
    for name in TRIGGERS:
        active(name).click()
        expect(active(name)).to_be_checked()
    shot(page, "triggers", page.get_by_text("When a query on fleet changes"))
    # Nobody wants a build of this project every night.
    for name in TRIGGERS:
        active(name).click()
        expect(active(name)).not_to_be_checked()
