import re

from playwright.sync_api import Page, Route

from e2e.screenshots.pictures import ENVIRONMENTS, open_page, shot


def test_runs(page: Page) -> None:
    def as_in_the_image(route: Route) -> None:
        answer = route.fetch()
        body = re.sub(r'/[^\s"]+(?=/[0-9a-f]+/lib/python)', ENVIRONMENTS, answer.text())
        route.fulfill(response=answer, body=body)

    # A warning in the log names the file that it is from.
    page.route("**/runs/*/logs?*", as_in_the_image)
    open_page(page, "/runs")
    runs = page.get_by_role("table").get_by_role("link")
    shot(page, "runs", runs.first)

    # The first run ran every step. The step train_churn writes the model.
    runs.last.click()
    page.get_by_role("button", name=re.compile("^train_churn")).click()
    shot(page, "run-detail", page.get_by_role("button", name="Log"))


def test_run_that_waits_for_an_approval(page: Page) -> None:
    open_page(page, "/runs", "prod")
    page.get_by_role("table").get_by_role("link").first.click()
    shot(page, "run-approval", page.get_by_role("button", name="Approve"))
