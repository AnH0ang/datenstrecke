import re

import pytest
from playwright.sync_api import Page

from e2e.screenshots.pictures import open_page, shot


@pytest.mark.usefixtures("bikeshare", "playground")
def test_search_in_all_projects(page: Page) -> None:
    open_page(page, "/runs")
    page.get_by_role("table").wait_for()
    page.keyboard.press("ControlOrMeta+k")
    page.keyboard.type("trips")
    shot(page, "search-projects", page.get_by_role("option", name=re.compile("^trips Certified")))
