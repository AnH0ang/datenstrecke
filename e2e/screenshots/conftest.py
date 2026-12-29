from typing import Any

import pytest
from playwright.sync_api import BrowserContext


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict[str, Any]) -> dict[str, Any]:
    window = {"width": 1280, "height": 800}
    look = {"viewport": window, "device_scale_factor": 2, "color_scheme": "light", "locale": "en-GB"}
    return {**browser_context_args, **look}


@pytest.fixture
def context(context: BrowserContext) -> BrowserContext:
    # From top to bottom, the flow fits the window better.
    context.add_init_script("localStorage.setItem('flow-direction-down', 'true')")
    return context
