import os
import time
from typing import Any

import httpx

# The project that most tests are about. e2e/samples.py says what is in it.
PROJECT = "churn"

# The stack of docker-compose.e2e.yml and its administrator.
STACK = f"http://localhost:{os.environ.get('E2E_PORT', '8090')}"
EMAIL = "admin@example.com"
PASSWORD = "only-for-e2e"


def administrator() -> httpx.Client:
    client = httpx.Client(base_url=STACK, timeout=200)
    # Every page sets the cookie against forged requests.
    client.get("/sign-in")
    Api(client).post("/session/create", {"email": EMAIL, "password": PASSWORD})
    return client


class Api:
    """The API of the server. Most of it is about one project."""

    def __init__(self, client: httpx.Client, project: str = PROJECT) -> None:
        self.client = client
        self.project = f"/projects/{project}"

    def get(self, path: str, **query: str) -> Any:
        answer = self.client.get(f"/api/v1{path}", params=query)
        assert answer.is_success, f"{path}: {answer.status_code} {answer.text}"
        return answer.json()

    def post(self, path: str, data: Any = None, *, check: bool = True, **query: str) -> Any:
        """Sends JSON. Without `check`, an error is fine too."""
        token = {"X-CSRFToken": self.client.cookies.get("csrftoken") or ""}
        answer = self.client.post(f"/api/v1{path}", json=data or {}, params=query, headers=token)
        if check:
            assert answer.is_success, f"{path}: {answer.status_code} {answer.text}"
        return answer.json() if answer.content else None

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
