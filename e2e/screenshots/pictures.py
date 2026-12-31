import time
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import Image, ImageChops
from playwright.sync_api import Locator, Page, expect

from e2e.api import PROJECT

IMAGES = Path(__file__).parents[2] / "apps/docs/content/docs/images"
# The branch that a new project opens on.
BRANCH = "first-steps"


def resize(page: Page, height: int = 920) -> None:
    """The window for a page of a project. Another height is for a page that goes on below."""
    # Wide enough for the statistics of a dataset, and high enough for every entry of the sidebar.
    page.set_viewport_size({"width": 1340, "height": height})


def open_page(page: Page, path: str, env: str = BRANCH, project: str = PROJECT) -> None:
    resize(page)
    page.goto(f"/projects/{project}{path}?env={env}")


def shot(page: Page, name: str, ready: Locator) -> None:
    """Writes <name>.png and <name>-dark.png for the documentation, once `ready` shows and nothing loads or moves."""
    expect(ready).to_be_visible()
    # Nothing is pointed at.
    page.mouse.move(0, 0)
    # The Studio follows the system, so both show the same moment.
    write(page, f"{name}-dark", "dark")
    write(page, name, "light")


def write(page: Page, name: str, mode: Literal["light", "dark"]) -> None:
    page.emulate_media(color_scheme=mode)
    expect(page.locator("html.dark")).to_have_count(1 if mode == "dark" else 0)
    expect(page.locator("[aria-busy=true]")).to_have_count(0)
    path = IMAGES / f"{name}.png"
    picture = still(page)
    if not path.exists() or differ(path.read_bytes(), picture):
        path.write_bytes(picture)


def still(page: Page) -> bytes:
    """The first picture that is the same as the one before it."""
    deadline = time.monotonic() + 30
    before, picture = b"", page.screenshot(animations="disabled")
    while picture != before:
        assert time.monotonic() < deadline, "The page does not come to rest"
        page.wait_for_timeout(100)
        before, picture = picture, page.screenshot(animations="disabled")
    return picture


def differ(old: bytes, new: bytes) -> bool:
    """Whether a person can see a difference. A picture that looks the same is not worth a commit."""
    before, after = (Image.open(BytesIO(picture)).convert("RGB") for picture in (old, new))
    if before.size != after.size:
        return True
    return max(ImageChops.difference(before, after).tobytes()) > 50
