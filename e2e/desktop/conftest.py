"""The desktop app, built from the checkout and started by Electron, with Playwright connected to its windows."""

import re
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, Playwright

HERE = Path(__file__).parent
APP = HERE.parents[1] / "apps" / "desktop"


@dataclass(frozen=True)
class Desktop:
    browser: Browser
    folder: Path

    def page(self, *, showing: str) -> Page:
        """The window with an address that contains `showing`, once it is there."""
        context = self.browser.contexts[0]
        found = next((page for page in context.pages if showing in page.url), None)
        return found or context.wait_for_event("page", lambda page: showing in page.url)

    def opened(self, page: Page) -> str:
        """The address that the app has opened in the browser of the computer."""
        file = self.folder / "opened"
        for _ in range(50):
            if file.exists():
                return file.read_text()
            page.wait_for_timeout(100)
        raise AssertionError("The app has opened nothing in the browser")

    def link_open(self, link: str) -> None:
        """What macOS does when a browser opens a link of the app."""
        part = self.folder / "link.new"
        part.write_text(link)
        part.rename(self.folder / "link")


@pytest.fixture
def desktop(playwright: Playwright, tmp_path: Path) -> Iterator[Callable[[], Desktop]]:
    """Starts the app. A second start finds what the first one has left."""
    electron = subprocess.run(
        ["node", "-p", "require('electron')"], cwd=APP, check=True, capture_output=True, text=True
    ).stdout.strip()
    running: list[tuple[subprocess.Popen[str], Browser]] = []

    def stop() -> None:
        while running:
            process, browser = running.pop()
            browser.close()
            process.terminate()
            process.wait(10)

    def start() -> Desktop:
        stop()
        process = subprocess.Popen(
            [electron, HERE / "app.mjs", f"--user-data-dir={tmp_path}", "--remote-debugging-port=0", "--lang=en"],
            stderr=subprocess.PIPE,
            text=True,
        )
        assert process.stderr
        address = next(found[1] for line in process.stderr if (found := re.search(r"listening on (ws://\S+)", line)))
        browser = playwright.chromium.connect_over_cdp(address)
        running.append((process, browser))
        return Desktop(browser=browser, folder=tmp_path)

    yield start
    stop()
