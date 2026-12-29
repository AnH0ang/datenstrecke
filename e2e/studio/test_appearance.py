import re

from playwright.sync_api import Page, Route, expect


def test_a_chosen_look_applies_at_once_stays_and_can_be_reset(page: Page) -> None:
    studio = page.locator("html")
    page.goto("/appearance")
    expect(page.get_by_role("button", name="Reset to default")).to_be_disabled()

    for name in ["Dark", "Moss", "Orange", "Inter", "Large"]:
        page.get_by_role("radio", name=name, exact=True).click()
    expect(studio).to_have_class(re.compile("dark"))
    expect(studio).to_have_attribute("data-palette", "moss")
    expect(studio).to_have_css("--main", "#ff9a3d")
    expect(studio).to_have_css("font-size", "18px")
    expect(page.locator("body")).to_have_css("font-family", re.compile('^"Inter Variable"'))

    # Without the Studio, the page of the server alone has to keep a dark page from flashing white.
    def without_scripts(route: Route) -> None:
        if route.request.resource_type == "script":
            route.abort()
        else:
            route.continue_()

    page.route("**/static/studio/**", without_scripts)
    page.goto("/account")
    expect(studio).to_have_class(re.compile("dark"))
    expect(studio).to_have_attribute("data-palette", "moss")
    page.unroute("**/static/studio/**")

    page.goto("/appearance")
    expect(page.get_by_role("radio", name="Moss")).to_be_checked()
    page.get_by_role("button", name="Reset to default").click()
    expect(page.get_by_role("radio", name="Paper")).to_be_checked()
    expect(studio).not_to_have_class(re.compile("dark"))
    expect(studio).to_have_css("font-size", "16px")


def test_a_dark_accent_is_lightened_until_its_text_can_be_read(page: Page) -> None:
    page.goto("/appearance")
    page.get_by_label("Code of the accent").fill("#7a0019")
    expect(page.get_by_text(re.compile("^Shown as #"))).to_be_visible()
    expect(page.locator("html")).not_to_have_css("--main", "#7a0019")
