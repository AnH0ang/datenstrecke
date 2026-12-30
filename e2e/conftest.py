"""What the tests of the Studio and the pictures of the documentation share: a browser that is signed in."""

import zlib
from collections.abc import Iterator
from typing import Any

import pytest
from playwright.sync_api import Browser, StorageState, expect

from e2e.api import EMAIL, PASSWORD, STACK, Api, administrator
from e2e.samples import sample

# Everything takes longer on a busy machine, such as the first preview of a project.
expect.set_options(timeout=30_000)


@pytest.fixture(scope="session")
def base_url() -> str:
    return STACK


@pytest.fixture(scope="session")
def signed_in(browser: Browser, base_url: str) -> StorageState:
    """The session of the administrator. Each pytest worker signs in once."""
    with browser.new_context(base_url=base_url) as context:
        page = context.new_page()
        page.goto("/sign-in")
        page.get_by_label("E-mail").fill(EMAIL)
        page.get_by_label("Password").fill(PASSWORD)
        page.get_by_role("button", name="Sign in", exact=True).click()
        # The page itself depends on whether there is a project yet.
        expect(page.get_by_role("link", name="Inbox")).to_be_visible()
        return context.storage_state()


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict[str, Any], signed_in: StorageState) -> dict[str, Any]:
    return {**browser_context_args, "storage_state": signed_in}


@pytest.fixture(scope="session")
def api() -> Api:
    return Api(administrator())


@pytest.fixture(scope="session")
def churn(api: Api) -> str:
    return sample(api, "churn")


@pytest.fixture(scope="session")
def bikeshare(api: Api) -> str:
    return sample(api, "bikeshare")


@pytest.fixture(scope="session")
def playground(api: Api) -> str:
    return sample(api, "playground")


@pytest.fixture
def branch(api: Api, churn: str, request: pytest.FixtureRequest) -> Iterator[str]:
    """A branch of `churn` for one test alone, so that tests can run side by side.

    It starts with what is built in `prod`, and is deleted afterwards.
    """
    name = f"e2e-{zlib.crc32(request.node.nodeid.encode()):08x}"
    # Left over from a run that was stopped.
    api.post(f"{api.project}/branches/delete", {"name": name}, check=False)
    api.branch(name)
    yield name
    api.post(f"{api.project}/branches/delete", {"name": name})
