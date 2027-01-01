from base64 import b64encode
from re import Pattern

from playwright.sync_api import Locator, Page, expect


def card(page: Page, name: str) -> Locator:
    """The card of a dataset or of a transform."""
    return page.locator(f'.react-flow__node[data-id="{name}"]')


def edge(page: Page, source: str, target: str) -> Locator:
    """A wire between a dataset and a transform. Its id ends with the port of the transform."""
    return page.locator(f'.react-flow__edge[data-id^="{source}>{target}:"]')


def add_button(page: Page) -> Locator:
    return page.get_by_role("toolbar", name="Canvas").get_by_role("button", name="Add", exact=True)


def add_after(page: Page, name: str) -> Locator:
    """The port of a dataset."""
    return page.get_by_role("button", name=f"Add a transform after {name}", exact=True)


def inspector(page: Page) -> Locator:
    return page.get_by_role("complementary", name="Inspector")


def check_passed(page: Page) -> Locator:
    return page.get_by_role("button", name="Check passed")


def assistant(page: Page) -> Locator:
    """The assistant, brought to the front of the pane beside the canvas."""
    page.get_by_role("radio", name="Assistant").click()
    return page.get_by_role("region", name="Assistant")


def choose(field: Locator, option: str | Pattern[str]) -> None:
    """Picks an option of a list that opens on a click."""
    field.click()
    field.page.get_by_role("option", name=option).click()


def scroll_to_lines(page: Page, *lines: str) -> None:
    """Turns the wheel over the editor until it shows the lines, because it draws only the ones in view."""
    page.locator(".monaco-editor").hover()
    shown = [page.get_by_text(line).last for line in lines]
    for _ in range(50):
        if all(line.is_visible() for line in shown):
            break
        # How far one turn goes depends on the platform.
        page.mouse.wheel(0, 60)
        page.wait_for_timeout(200)
    for line in shown:
        expect(line).to_be_visible()


def paste(page: Page, text: str) -> None:
    """Pastes a text on the page, without the clipboard of the machine."""
    page.evaluate(
        """text => {
          const data = new DataTransfer();
          data.setData("text/plain", text);
          const paste = { clipboardData: data, bubbles: true, cancelable: true };
          document.body.dispatchEvent(new ClipboardEvent("paste", paste));
        }""",
        text,
    )


def drop(target: Locator, name: str, content: bytes) -> None:
    """Drags a file from the computer onto an element, and lets go of it there."""
    target.evaluate(
        """(element, [name, content]) => {
          const bytes = Uint8Array.from(atob(content), sign => sign.charCodeAt(0));
          const data = new DataTransfer();
          data.items.add(new File([bytes], name));
          for (const type of ["dragover", "drop"])
            element.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: data }));
        }""",
        [name, b64encode(content).decode()],
    )
