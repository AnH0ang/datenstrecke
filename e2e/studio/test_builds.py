import re

from playwright.sync_api import Page, Route, expect

from e2e.api import PROJECT, Api


def build(page: Page, *, force: bool = False) -> None:
    """Starts a build on the page of a dataset."""
    page.locator("#header-actions, main").get_by_role("button", name="Build", exact=True).first.click()
    dialog = page.get_by_role("dialog")
    if force:
        dialog.get_by_role("button", name="Parameters, date and force").click()
        dialog.get_by_role("switch").click()
    dialog.get_by_role("button", name=re.compile(r"^Build \d+ steps?$")).click()
    expect(page.get_by_text("The build has started")).to_be_visible()


def test_the_end_of_an_own_build_is_told_on_any_page(page: Page, api: Api, branch: str) -> None:
    def runs_of_branch(route: Route) -> None:
        """All tests have the same account, so the builds of the others would be told here as well."""
        answer = route.fetch()
        runs = [run for run in answer.json()["runs"] if run["environment"] == branch]
        route.fulfill(response=answer, json={"runs": runs})

    page.route("**/runs/own", runs_of_branch)
    message = page.locator("[data-sonner-toast]")
    page.goto(f"/projects/{PROJECT}/datasets/activity?env={branch}")
    build(page, force=True)
    page.get_by_role("link", name="All projects").or_(page.get_by_role("link", name="Reports")).first.click()
    succeeded = message.filter(has_text="The build succeeded")
    expect(succeeded).to_contain_text(f"{PROJECT} · {branch} · activity", timeout=60_000)
    expect(succeeded).to_have_count(1)
    succeeded.get_by_role("button", name="Open run").click()
    expect(page).to_have_url(re.compile(r"/runs/[0-9a-f-]+\?env="))

    # What had ended before a page was opened is not told, and the message of a failure stays until it is closed.
    broken = ("n_events: COUNT(*)", "n_events: COUNT(*) / 0 + CAST('x' AS INTEGER)")
    api.edit(branch, "flows/features.yaml", *broken, "Break it")
    page.goto(f"/projects/{PROJECT}/datasets/activity?env={branch}")
    build(page)
    page.get_by_role("link", name="Reports").first.click()
    failed = message.filter(has_text="The build failed")
    expect(failed).to_be_visible(timeout=60_000)
    expect(succeeded).to_have_count(0)
    page.wait_for_timeout(5_000)
    expect(failed).to_be_visible()
    failed.get_by_role("button", name="Close the message").click()
    expect(failed).to_have_count(0)
