"""Immutable snapshots on an fsspec URL. A snapshot exists once its manifest exists."""

import io
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Annotated

import fsspec
import polars as pl
from pydantic import BaseModel, BeforeValidator, Field

from datenstrecke.checks import CheckResult
from datenstrecke.connections.types.reading import FileCount, Reading
from datenstrecke.core.exceptions import StepError
from datenstrecke.core.family import unset
from datenstrecke.core.kinds import Kind
from datenstrecke.learning.model import ModelManifest
from datenstrecke.learning.report import Report
from datenstrecke.snapshots.history import KEPT, Build
from datenstrecke.snapshots.record import Record
from datenstrecke.snapshots.statistics import ColumnStats, statistics

STOPPED = ".stopped.json"
MOMENT = "%Y%m%dT%H%M%S%f"
"""How the name of a file in the history starts, so that the files sort by time."""


class Output(BaseModel):
    file: str
    rows: int
    size: int
    columns: list[ColumnStats]


class Parts(BaseModel):
    """What a fingerprint is made of, kept so that a stale step can say what changed. Inputs are datasets."""

    definition: str = ""
    variables: dict[str, str] = {}
    inputs: dict[str, str] = {}
    source: str = ""
    code: str = ""
    lock: str = ""
    rebuilt: str = Field(default="", exclude_if=unset)
    """When the step was built once more although nothing else had changed. The new rows are a snapshot of their own,
    because checks, approvals and other environments count on the ones from before."""


class Manifest(BaseModel):
    """One snapshot of a dataset."""

    node: str
    # Snapshots from before datasets had this name call a table `dataset`.
    kind: Annotated[Kind, BeforeValidator(lambda kind: "table" if kind == "dataset" else kind)] = "table"
    transform: str = ""
    """What wrote it. Empty for a dataset that was read from its connection."""
    type: str
    """The type of the transform, or `input`."""
    fingerprint: str
    parts: Parts
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    duration: float = 0
    peak_memory: int | None = None
    commit: str = ""
    run_date: str = ""
    output: Output | None = None
    """The rows. A model has none."""
    model: ModelManifest | None = None
    metrics: dict[str, float] = {}
    report: Report | None = None
    files: FileCount | None = Field(default=None, exclude_if=unset)
    """What was read and what was kept. Only a dataset that reads the changed files has it."""

    @property
    def rows(self) -> int | None:
        return self.output.rows if self.output else None


class Store:
    def __init__(self, url: str, project: str) -> None:
        self.files, base = fsspec.core.url_to_fs(url)
        self.root = f"{base.rstrip('/')}/{project}"
        self.remote = "://" in url and not url.startswith("file://")

    def folder(self, node: str, fingerprint: str) -> str:
        return f"{self.root}/{node}/{fingerprint}"

    def location(self, path: str) -> str:
        """A path as Polars wants it: with its scheme for a bucket, plain for a disk."""
        return self.files.unstrip_protocol(path) if self.remote else path

    def read(self, path: str) -> bytes | None:
        try:
            return self.files.cat_file(path)
        except FileNotFoundError:
            return None

    def write(self, path: str, content: bytes) -> None:
        self.files.makedirs(path.rsplit("/", 1)[0], exist_ok=True)
        with self.files.open(path, "wb") as file:
            file.write(content)

    def delete(self, path: str) -> None:
        if self.files.exists(path):
            self.files.rm(path, recursive=True)

    def manifest_get(self, node: str, fingerprint: str) -> Manifest | None:
        found = self.read(f"{self.folder(node, fingerprint)}/manifest.json")
        return Manifest.model_validate_json(found) if found else None

    def manifest_put(self, manifest: Manifest) -> None:
        folder = self.folder(manifest.node, manifest.fingerprint)
        self.write(f"{folder}/manifest.json", manifest.model_dump_json().encode())

    def sample_get(self, manifest: Manifest) -> pl.DataFrame | None:
        """Some of the rows that a model learned from. A version from before they were kept has none."""
        found = self.read(f"{self.folder(manifest.node, manifest.fingerprint)}/sample.parquet")
        return pl.read_parquet(found) if found else None

    def sample_put(self, node: str, fingerprint: str, sample: pl.DataFrame) -> None:
        content = io.BytesIO()
        sample.write_parquet(content)
        self.write(f"{self.folder(node, fingerprint)}/sample.parquet", content.getvalue())

    def reading_get(self, manifest: Manifest) -> Reading | None:
        """The files behind a snapshot. They are not in the manifest, because there can be very many."""
        found = self.read(f"{self.folder(manifest.node, manifest.fingerprint)}/files.json")
        return Reading.model_validate_json(found) if found else None

    def reading_put(self, node: str, fingerprint: str, reading: Reading) -> None:
        self.write(f"{self.folder(node, fingerprint)}/files.json", reading.model_dump_json().encode())

    def checks_get(self, node: str, fingerprint: str) -> dict[str, CheckResult]:
        found = json.loads(self.read(f"{self.folder(node, fingerprint)}/checks.json") or "[]")
        return {item["key"]: CheckResult.model_validate(item) for item in found}

    def checks_put(self, node: str, fingerprint: str, results: list[CheckResult]) -> None:
        merged = self.checks_get(node, fingerprint) | {result.key: result for result in results}
        content = json.dumps([result.model_dump(mode="json") for result in merged.values()])
        self.write(f"{self.folder(node, fingerprint)}/checks.json", content.encode())

    def rebuilt_get(self, node: str, fingerprint: str) -> str:
        """Which build of a definition is the newest good one, if it was built more than once. `fingerprint` is the one
        of its first build."""
        return (self.read(f"{self.folder(node, fingerprint)}/rebuilt.txt") or b"").decode()

    def rebuilt_put(self, node: str, fingerprint: str, rebuilt: str) -> None:
        if rebuilt > self.rebuilt_get(node, fingerprint):
            self.write(f"{self.folder(node, fingerprint)}/rebuilt.txt", rebuilt.encode())

    def history_folder(self, environment: str) -> str:
        """What the builds of an environment measured. A name of a branch can have a slash."""
        return f"{self.root}/.history/{environment.replace('/', '__')}"

    def history_file(self, environment: str, manifest: Manifest, *, stopped: bool = False) -> str:
        """The files of a dataset sort by the time of the build. A build that a check stopped has a name of its own."""
        folder = f"{self.history_folder(environment)}/{manifest.node}"
        ending = STOPPED if stopped else ".json"
        return f"{folder}/{manifest.created_at.strftime(MOMENT)}-{manifest.fingerprint}{ending}"

    def history_files(self, environment: str, node: str, *, stopped: bool = False) -> list[str]:
        """The files of the builds that became current, or of the ones that a check stopped, the newest last."""
        files = sorted(self.files.glob(f"{self.history_folder(environment)}/{node}/*.json"))
        return [file for file in files if file.endswith(STOPPED) == stopped]

    def history_get(self, environment: str, manifest: Manifest, builds: int) -> list[Build]:
        """The last builds that became current in an environment before a snapshot, the newest last."""
        own = self.history_file(environment, manifest)
        files = [file for file in self.history_files(environment, manifest.node) if file < own][-builds:]
        found = self.files.cat(files) if files else {}
        return [Build.model_validate_json(found[file]) for file in files]

    def history_put(
        self,
        environment: str,
        manifest: Manifest,
        results: Iterable[CheckResult] = (),
        versions: dict[str, str] | None = None,
        *,
        stopped: bool = False,
    ) -> None:
        """Remember what a build measured, also once its snapshot is deleted."""
        if not manifest.output:
            return
        record = Record.measured(manifest, results, versions, stopped=stopped)
        # The name of the file says when it was built, and what.
        content = record.model_dump_json(exclude={"fingerprint", "built_at"}).encode()
        self.write(self.history_file(environment, manifest, stopped=stopped), content)
        if not stopped:
            # It passes now, because a person or a new bound let it through.
            self.delete(self.history_file(environment, manifest, stopped=True))
        for old in self.history_files(environment, manifest.node, stopped=stopped)[:-KEPT]:
            self.delete(old)

    def history_list(self, environment: str, node: str) -> list[Record]:
        """Every build of a dataset that an environment remembers, with the ones that a check stopped."""
        files = [file for stopped in (False, True) for file in self.history_files(environment, node, stopped=stopped)]
        found = self.files.cat(files) if files else {}
        records = {}
        # What was current and fails with a new bound is there twice. The last one says how it stands now.
        for file in files:
            name = file.rsplit("/", 1)[1].removesuffix(STOPPED).removesuffix(".json")
            built_at, fingerprint = name.split("-")
            moment = datetime.strptime(built_at, MOMENT).replace(tzinfo=UTC)
            content = json.loads(found[file])
            records[name] = Record.model_validate({**content, "fingerprint": fingerprint, "built_at": moment})
        return [records[name] for name in sorted(records)]

    def scan(self, manifest: Manifest) -> pl.LazyFrame:
        if manifest.output is None:
            raise StepError(f"{manifest.node} is a {manifest.kind} and has no rows")
        return pl.scan_parquet(self.location(self.rows_path(manifest)))

    def rows_path(self, manifest: Manifest) -> str:
        assert manifest.output
        return f"{self.folder(manifest.node, manifest.fingerprint)}/{manifest.output.file}"

    def rows_sink(self, path: str, frame: pl.LazyFrame) -> None:
        """Write rows as Parquet, piece by piece."""
        self.files.makedirs(path.rsplit("/", 1)[0], exist_ok=True)
        frame.sink_parquet(self.location(path))

    def rows_write(self, node: str, fingerprint: str, frame: pl.LazyFrame, attempt: str) -> Output:
        folder, file = self.folder(node, fingerprint), f"data-{attempt}.parquet"
        self.files.makedirs(folder, exist_ok=True)
        location = self.location(f"{folder}/{file}")
        frame.sink_parquet(location)
        written = pl.scan_parquet(location)
        rows = written.select(pl.len()).collect().item()
        size = self.files.size(f"{folder}/{file}") or 0
        return Output(file=file, rows=rows, size=size, columns=statistics(written, rows))
