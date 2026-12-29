import re

import pytest
from playwright.sync_api import Page

from e2e.api import PROJECT
from e2e.screenshots.pictures import open_page, shot


@pytest.mark.usefixtures("bikeshare", "playground")
def test_projects(page: Page) -> None:
    page.goto("/")
    shot(page, "projects", page.get_by_role("link", name=PROJECT))


def test_overview_of_a_project(page: Page, bikeshare: str) -> None:
    open_page(page, "/overview", "prod", bikeshare)
    shot(page, "project-overview", page.get_by_role("heading", name="Bike share", exact=True))


@pytest.mark.usefixtures("bikeshare", "playground")
def test_new_project(page: Page) -> None:
    page.goto("/")
    page.get_by_role("button", name="New project").click()
    page.get_by_role("radio", name=re.compile("^Example")).click()
    page.get_by_label("Key").fill(PROJECT)
    page.get_by_label("Description").fill("Weekly churn scores for the retention team.")
    shot(page, "new-project", page.get_by_role("button", name="Create project"))
