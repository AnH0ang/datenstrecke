"""What `ds.dataset()` and `ds.model()` read: the REST API of a server, or of the engine on this machine.

In a notebook of the Studio the server is known. Anywhere else, the engine is started for the project folder around the
caller, answers under the same addresses, and ends with this process.
"""

import atexit
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import httpx
import polars as pl

from datenstrecke.errors import StepError
from datenstrecke.learning.model import Model, ModelManifest
from datenstrecke.program import program_find
from datenstrecke.tracking import Tracker


@dataclass(frozen=True)
class Client:
    """One environment of one project."""

    http: httpx.Client
    environment: str
    files: Path = field(default_factory=lambda: Path(tempfile.mkdtemp(prefix="datenstrecke-")))
    """Snapshots that were read. They never change, so each is fetched once."""

    @classmethod
    @cache
    def open(cls) -> "Client":
        environment = os.environ.get("DATENSTRECKE_ENV", "dev")
        url, token = os.environ.get("DATENSTRECKE_URL"), os.environ.get("DATENSTRECKE_TOKEN", "")
        if url:
            address, token = f"{url.rstrip('/')}/api/v1/projects/{project_of(url, token)}", token
        else:
            address, token = engine_start(environment)
        http = httpx.Client(base_url=address, headers={"Authorization": f"Bearer {token}"}, timeout=600)
        client = cls(http, environment)
        atexit.register(shutil.rmtree, client.files, ignore_errors=True)
        return client

    def dataset(self, name: str) -> pl.LazyFrame:
        """The rows of the current snapshot."""
        with self.http.stream("GET", f"/nodes/{name}/data", params={"env": self.environment}) as response:
            accepted(response)
            fingerprint = response.headers["ETag"].strip('"')
            path = self.files / f"{name}-{fingerprint}.parquet"
            if not path.exists():
                draft = path.with_suffix(".part")
                with draft.open("wb") as file:
                    for piece in response.iter_bytes(1024 * 1024):
                        file.write(piece)
                draft.rename(path)
        return pl.scan_parquet(path)

    def model(self, name: str) -> Model:
        """The estimator comes from MLflow, and the engine says which version is the current one."""
        query = {"env": self.environment}
        found = accepted(self.http.get(f"/models/{name}/current", params=query)).json()
        rows = accepted(self.http.get(f"/models/{name}/sample", params=query))
        sample = pl.read_ipc_stream(rows.content) if rows.content else None
        manifest = ModelManifest.model_validate(found["manifest"])
        return Tracker(**found["tracking"]).model_load(manifest, found["metrics"], sample)


def accepted(response: httpx.Response) -> httpx.Response:
    """The answer, or what the engine says about why there is none."""
    if response.is_success:
        return response
    response.read()
    if "application/json" in response.headers.get("Content-Type", ""):
        raise StepError(response.json()["message"])
    raise StepError(f"The engine answered {response.status_code} {response.reason_phrase}")


def project_of(url: str, token: str) -> str:
    """The project that a token works in."""
    if named := os.environ.get("DATENSTRECKE_PROJECT"):
        return named
    answer = httpx.get(f"{url.rstrip('/')}/api/v1/projects", headers={"Authorization": f"Bearer {token}"}, timeout=30)
    projects = accepted(answer).json()["projects"]
    if not projects:
        raise StepError("The token sees no project")
    return projects[0]["slug"]


def engine_start(environment: str) -> tuple[str, str]:
    """Starts the engine for the project around the current folder. Returns its address and the key to it."""
    # The engine ends when its input does, and that happens with this process, however it ends.
    process = subprocess.Popen(
        [program_find(), "serve", "--env", environment], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    first = process.stdout.readline() if process.stdout else ""
    if not first:
        raise StepError("The engine did not start. Look at what it says above")
    told: dict[str, Any] = json.loads(first)
    return told["url"], told["token"]
