from typing import Any

import pytest
from playwright.sync_api import Playwright


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict[str, Any], playwright: Playwright) -> dict[str, Any]:
    window = {"width": 1440, "height": 900}
    return {**browser_context_args, **playwright.devices["Desktop Chrome"], "viewport": window}
