"""The REST API of the engine that has started this process. It is the only way between the two."""

import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import polars as pl

from datenstrecke.context import Context, value_read
from datenstrecke.errand import Answer, Errand
from datenstrecke.tracking import Tracker

PIECE = 1024 * 1024


@dataclass(frozen=True)
class Bridge:
    """What a process can ask the engine. `scratch` is where rows are on their way."""

    http: httpx.Client
    scratch: Path = field(default_factory=lambda: Path(tempfile.mkdtemp(prefix="datenstrecke-")))

    @classmethod
    def connect(cls) -> "Bridge":
        # The code of the project has no business here, so it does not find the token.
        address, token = os.environ.pop("DATENSTRECKE_BRIDGE"), os.environ.pop("DATENSTRECKE_BRIDGE_TOKEN")
        headers = {"Authorization": f"Bearer {token}"}
        return cls(
            httpx.Client(base_url=address, headers=headers, timeout=httpx.Timeout(None, connect=10), trust_env=False)
        )

    def next(self) -> dict[str, Any] | None:
        """Waits until there is something to do. None when the engine has nothing more for this process."""
        while True:
            try:
                found = self.http.get("/errands/next")
            except httpx.TransportError:
                return None
            if found.is_error:
                return None
            if found.status_code == httpx.codes.OK:
                return found.json()

    def open(self, told: dict[str, Any]) -> Errand:
        """An errand with its rows. Models are only loaded where there are some, because that takes seconds."""
        place, context = told["place"], told["context"]
        tracker = Tracker(**place["tracking"])
        return Errand(
            kind=told["kind"],
            settings=told["settings"],
            context=Context(
                run_date=date.fromisoformat(context["run_date"]) if context["run_date"] else date.today(),
                environment=context["environment"],
                params={name: value_read(value) for name, value in context["params"].items()},
                root=Path(place["folder"]),
            ),
            frames={name: self.fetch(told["id"], name) for name in told["tables"]},
            models={port: self.model(told["id"], port, tracker, model) for port, model in told["models"].items()},
            tracker=tracker,
            tags=told["tags"],
        )

    def place(self, errand: str, name: str) -> Path:
        """A file for the rows of a table. Each errand has a folder of its own, so none writes over what one before it
        may still have open."""
        folder = self.scratch / errand
        folder.mkdir(exist_ok=True)
        return folder / f"{name}.arrow"

    def tidy(self, errand: str) -> None:
        shutil.rmtree(self.scratch / errand, ignore_errors=True)

    def model(self, errand: str, port: str, tracker: Tracker, told: dict[str, Any]) -> Any:
        from datenstrecke.learning.model import ModelManifest

        sample = self.fetch(errand, f"{port}__sample").collect() if told["sampled"] else None
        return tracker.model_load(ModelManifest.model_validate(told["manifest"]), told["metrics"], sample)

    def fetch(self, errand: str, name: str) -> pl.LazyFrame:
        path = self.place(errand, f"in-{name}")
        with self.http.stream("GET", f"/errands/{errand}/tables/{name}") as found, path.open("wb") as file:
            found.raise_for_status()
            for piece in found.iter_bytes(PIECE):
                file.write(piece)
        return pl.scan_ipc(path)

    def answer(self, errand: str, found: Answer, used: Callable[[], list[str]] = list, *, stays: bool = False) -> None:
        """Sends the tables first, and then the answer. `used` are the modules that the next process should have, and
        `stays` says that this one takes another errand."""
        for name, frame in found.tables.items():
            path = self.place(errand, f"out-{name}")
            frame.sink_ipc(path, compression="uncompressed", compat_level=pl.CompatLevel.newest())
            self.http.put(f"/errands/{errand}/tables/{name}", content=pieces(path)).raise_for_status()
        self.reply(errand, {"value": found.value, "tables": list(found.tables), "used": used(), "stays": stays})

    def reply(self, errand: str, body: dict[str, Any]) -> None:
        silence()
        self.http.post(f"/errands/{errand}/answer", json=body).raise_for_status()


def silence() -> None:
    """Say on both streams that nothing comes any more, so that a log is complete when the answer arrives."""
    for stream in (sys.stdout, sys.stderr):
        stream.flush()
        stream.write("\x04end of output\n")
        stream.flush()


def pieces(path: Path) -> Iterator[bytes]:
    with path.open("rb") as file:
        while piece := file.read(PIECE):
            yield piece
