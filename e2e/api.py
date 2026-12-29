import os
import time
from typing import Any

from playwright.sync_api import BrowserContext, expect

# The projects of e2e/seed.py, which says what is in each of them.
PROJECT = "churn"
BIKES = "bikeshare"
UNBUILT = "playground"

# The running stack. Like the administrator below, it comes from the .env of the checkout.
STACK = os.environ.get("DATENSTRECKE_URL") or f"http://localhost:{os.environ.get('DATENSTRECKE_PORT', '8080')}"

# Everything takes longer on a busy machine, such as the first page that a development server compiles.
expect.set_options(timeout=30_000)


def sign_in(context: BrowserContext) -> None:
    page = context.new_page()
    page.goto("/sign-in")
    page.get_by_label("E-mail").fill(os.environ["DATENSTRECKE_ADMIN_EMAIL"])
    page.get_by_label("Password").fill(os.environ["DATENSTRECKE_ADMIN_PASSWORD"])
    with page.expect_response("**/session/create") as answer:
        page.get_by_role("button", name="Sign in", exact=True).click()
    # Said here, because an expectation that fails prints the page, with the password in it.
    assert answer.value.ok, f"{STACK} does not accept the administrator of .env"
    expect(page.get_by_role("heading", name="Projects")).to_be_visible()
    page.close()


class Api:
    """The API of the server, for whoever is signed in to the browser. Most of it is about one project."""

    def __init__(self, context: BrowserContext, project: str = PROJECT) -> None:
        self.context = context
        self.project = f"/projects/{project}"

    def get(self, path: str, **query: str | float | bool) -> Any:
        answer = self.context.request.get(f"/api/v1{path}", params=query)
        assert answer.ok, f"{path}: {answer.status} {answer.text()}"
        return answer.json()

    def post(self, path: str, data: Any = None, *, check: bool = True, **query: str | float | bool) -> Any:
        """Sends JSON. Without `check`, an error is fine too."""
        cookies = {cookie.get("name"): cookie.get("value", "") for cookie in self.context.cookies()}
        answer = self.context.request.post(
            f"/api/v1{path}",
            data={} if data is None else data,
            params=query,
            headers={"X-CSRFToken": cookies.get("csrftoken", ""), "Referer": "https://localhost"},
            timeout=200_000,
        )
        if check:
            assert answer.ok, f"{path}: {answer.status} {answer.text()}"
        return answer.json() if answer.body() else None

    def branch(self, name: str) -> None:
        self.post(f"{self.project}/branches/create", {"name": name, "start": "main"})

    def edit(self, branch: str, path: str, before: str, after: str, message: str = "Edit a flow") -> None:
        """Commits a file with a text replaced where it first occurs."""
        file = self.get(f"{self.project}/files/{path}", ref=branch)
        assert before in file["content"], f"{path} has no {before!r}"
        changed = {"path": path, "content": file["content"].replace(before, after, 1), "base_hash": file["hash"]}
        self.post(f"{self.project}/commits", {"branch": branch, "message": message, "files": [changed]})

    def build(self, env: str, *targets: str, end: str = "succeeded", **options: Any) -> str:
        """Builds datasets, or all of them, waits until the run has come to the expected end, and gives its id.

        The end `waiting` is a run where nothing is left to do before somebody decides about an approval.
        """
        run = self.post(f"{self.project}/build", {"targets": targets, **options}, env=env)["id"]
        # The first build of a project also installs its Python environment.
        deadline = time.monotonic() + 600
        while True:
            found = self.get(f"{self.project}/runs/{run}", env=env)
            left = {node["status"] for node in found["nodes"]} & {"queued", "running", "waiting"}
            state = "waiting" if left == {"waiting"} else found["status"]
            if state not in ("queued", "running"):
                break
            assert time.monotonic() < deadline, f"The build of {env} is still {state}. Is a worker running?"
            time.sleep(0.5)
        errors = [found["error"], *(f"{node['node']}: {node['error']}" for node in found["nodes"] if node["error"])]
        assert state == end, f"The build of {env} is {state}, not {end}. {'; '.join(errors)}"
        return run
