from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Browser, StorageState, expect

from e2e.api import EMAIL, PASSWORD


def test_somebody_enters_an_address_and_signs_in_with_a_password(desktop, base_url):
    app = desktop()
    connect = app.page(showing="index.html")
    connect.get_by_label("Address").fill("http://data.example.com")
    connect.get_by_role("button", name="Connect").click()
    expect(connect.get_by_role("alert")).to_contain_text("Use an address with https://")

    connect.get_by_label("Address").fill(f"{base_url}/sign-in")
    connect.get_by_role("button", name="Connect").click()
    studio = app.page(showing=base_url)
    studio.get_by_label("E-mail").fill(EMAIL)
    studio.get_by_label("Password").fill(PASSWORD)
    studio.get_by_role("button", name="Sign in", exact=True).click()
    expect(studio.get_by_role("link", name="Inbox")).to_be_visible()

    # The next start goes straight to the same server, and the session is still there.
    app = desktop()
    studio = app.page(showing=base_url)
    bar = studio.locator("[data-slot=title-bar]")
    studio.get_by_role("link", name="Inbox").click()
    studio.wait_for_url("**/inbox")
    bar.get_by_role("button", name="Back").click()
    studio.wait_for_url(f"{base_url}/")
    bar.get_by_role("button", name="Find").click()
    expect(studio.get_by_role("dialog")).to_be_visible()
    studio.keyboard.press("Escape")
    bar.get_by_role("button", name="Switch server").click()
    servers = app.page(showing="index.html").get_by_role("listitem")
    expect(servers).to_have_count(1)
    expect(servers).to_contain_text(urlsplit(base_url).netloc)


def test_the_browser_hands_its_sign_in_over(desktop, base_url, browser: Browser, signed_in: StorageState):
    app = desktop()
    connect = app.page(showing="index.html")
    connect.get_by_label("Address").fill(base_url)
    connect.get_by_role("button", name="Connect").click()
    studio = app.page(showing=base_url)
    expect(studio.get_by_label("E-mail")).to_be_visible()

    # The button for it is there with a provider such as Google, which this stack does not have.
    studio.evaluate("window.desktop.signIn('/account')")
    with browser.new_context(storage_state=signed_in) as context:
        page = context.new_page()
        page.goto(app.opened(studio))
        links: list[str] = []
        devtools = context.new_cdp_session(page)
        devtools.send("Page.enable")
        devtools.on("Page.frameRequestedNavigation", lambda event: links.append(event["url"]))
        expect(page.get_by_text(f"gets the account {EMAIL}")).to_be_visible()
        page.get_by_role("button", name="Open the app").click(no_wait_after=True)
        expect(page.get_by_role("status")).to_contain_text("Go on in the app")
    link = next(link for link in links if link.startswith("datenstrecke:"))
    assert parse_qs(urlsplit(link).query).keys() == {"code", "state"}

    app.link_open(link)
    expect(studio.get_by_role("button", name=EMAIL)).to_be_visible()
    assert urlsplit(studio.url).path == "/account"
