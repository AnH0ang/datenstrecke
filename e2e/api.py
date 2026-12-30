import os
import re
import time
from typing import Any

import httpx

# The project that most tests are about. e2e/samples.py says what is in it.
PROJECT = "churn"

# The stack of docker-compose.e2e.yml and its administrator.
STACK = f"http://localhost:{os.environ.get('E2E_PORT', '8090')}"
# Mailpit, which gets every mail of the stack.
MAILBOX = f"http://localhost:{os.environ.get('E2E_MAIL_PORT', '8091')}"
EMAIL = "admin@example.com"
PASSWORD = "only-for-e2e"


def administrator() -> httpx.Client:
    client = httpx.Client(base_url=STACK, timeout=200)
    # Every page sets the cookie against forged requests.
    client.get("/sign-in")
    Api(client).post("/session/create", {"email": EMAIL, "password": PASSWORD})
    return client


def mail_text(email: str, subject: str) -> str:
    """The newest mail about something. It can still be on its way."""
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        query = {"query": f'to:"{email}" subject:"{subject}"', "limit": "1"}
        if found := httpx.get(f"{MAILBOX}/api/v1/search", params=query).json()["messages"]:
            return httpx.get(f"{MAILBOX}/api/v1/message/{found[0]['ID']}").json()["Text"]
        time.sleep(0.2)
    raise AssertionError(f"No mail about {subject!r} came to {email}")


def mail_link(email: str, subject: str) -> str:
    """The link with a secret in such a mail."""
    [link] = re.findall(r"http\S+#\S+", mail_text(email, subject))
    return link


def person(name: str, email: str, password: str) -> httpx.Client:
    """Somebody who has signed up, maybe in an earlier run."""
    client = httpx.Client(base_url=STACK, timeout=200)
    client.get("/sign-in")
    api, account = Api(client), {"email": email, "password": password}
    if "user" not in api.post("/session/create", account, check=False):
        api.post("/account/sign-up/begin", {"email": email})
        secret = mail_link(email, "Confirm your e-mail address").partition("#")[2]
        # Another test can have been faster.
        api.post("/account/create", {"secret": secret, "name": name, "password": password}, check=False)
        api.post("/session/create", account)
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
