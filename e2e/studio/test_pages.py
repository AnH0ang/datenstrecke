import re

import pytest
from playwright.sync_api import Page, expect

from e2e.api import PROJECT

P = f"/projects/{PROJECT}"
PAGES = {
    "/": "Projects",
    "/inbox": "Inbox",
    "/account": "Account",
    "/appearance": "Appearance",
    "/roles": "Roles",
    "/access": "Access",
    "/connections": "Shared connections",
    "/pools": "Pools",
    "/system": "System",
    f"{P}/overview": PROJECT,
    f"{P}/runs": "Runs",
    f"{P}/datasets": "Datasets",
    f"{P}/datasets/features": "features",
    f"{P}/query": "Query",
    f"{P}/reports": "Reports",
    f"{P}/models": "Models",
    f"{P}/checks": "Checks",
    f"{P}/triggers": "Triggers",
    f"{P}/notebooks": "Notebooks",
    f"{P}/changes": re.compile("Changes"),
    f"{P}/settings/general": "General",
    f"{P}/settings/parameters": "Parameters",
    f"{P}/settings/python": "Python environment",
    f"{P}/settings/connections": "Connections",
    f"{P}/settings/assistant": "Assistant",
    f"{P}/settings/notifications": "Notifications",
    f"{P}/settings/members": "Members",
    f"{P}/settings/branches": "Branches",
    f"{P}/settings/audit": "Audit log",
}
# They have no title, but put their actions into the header.
EDITORS = [P, f"{P}/files", f"{P}/edit/summarize_activity"]

WIDER = """() => {
  const own = document.documentElement;
  const bar = document.querySelector("header");
  const main = bar?.nextElementSibling;
  return [own, bar, main].filter((item) => item && item.scrollWidth > item.clientWidth + 1).map((item) => item.tagName);
}"""


@pytest.mark.usefixtures("churn")
@pytest.mark.parametrize(("width", "height"), [(1440, 900), (1024, 768), (390, 844)])
def test_every_page_fits_the_window_and_logs_no_error(page: Page, width: int, height: int) -> None:
    problems: list[str] = []

    def fits(path: str) -> None:
        if wider := page.evaluate(WIDER):
            problems.append(f"{path} is wider than the window: {wider}")

    page.on("console", lambda said: problems.append(f"{page.url}: {said.text}") if said.type == "error" else None)
    page.on("pageerror", lambda error: problems.append(f"{page.url}: {error.message}"))
    page.set_viewport_size({"width": width, "height": height})
    for path, title in PAGES.items():
        page.goto(path)
        expect(page.get_by_role("heading", level=1, name=title)).to_be_visible()
        expect(page.locator("[aria-busy=true]")).to_have_count(0)
        fits(path)
    for path in EDITORS:
        page.goto(path)
        expect(page.locator("#header-actions, [role=toolbar]").get_by_role("button").first).to_be_visible()
        fits(path)
    assert problems == []
