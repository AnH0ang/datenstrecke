"""What the tests of the Studio and the pictures of the documentation share: a browser that is signed in."""

import zlib
from collections.abc import Iterator
from typing import Any

import pytest
from playwright.sync_api import Browser, BrowserContext, StorageState

from e2e.api import PROJECT, STACK, Api, sign_in


@pytest.fixture(scope="session")
def base_url() -> str:
    return STACK


@pytest.fixture(scope="session")
def signed_in(browser: Browser, base_url: str) -> StorageState:
    """The session of the administrator. Each pytest worker signs in once."""
    with browser.new_context(base_url=base_url) as context:
        sign_in(context)
        project = context.request.get(f"/api/v1/projects/{PROJECT}")
        assert project.ok, "The sample projects are missing: just seed"
        return context.storage_state()


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict[str, Any], signed_in: StorageState) -> dict[str, Any]:
    return {**browser_context_args, "storage_state": signed_in}


@pytest.fixture
def api(context: BrowserContext) -> Api:
    return Api(context)


@pytest.fixture
def branch(api: Api, request: pytest.FixtureRequest) -> Iterator[str]:
    """A branch for one test alone, so that tests can run side by side.

    It starts with what is built in `prod`, and is deleted afterwards.
    """
    name = f"e2e-{zlib.crc32(request.node.nodeid.encode()):08x}"
    # Left over from a run that was stopped.
    api.post(f"{api.project}/branches/delete", {"name": name}, check=False)
    api.branch(name)
    yield name
    api.post(f"{api.project}/branches/delete", {"name": name})
