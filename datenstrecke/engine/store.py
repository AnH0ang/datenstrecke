"""Immutable snapshots on an fsspec URL. A snapshot exists once its manifest exists."""

import io
import json
from datetime import UTC, datetime
from typing import Annotated

import fsspec
import polars as pl
from pydantic import BaseModel, BeforeValidator, Field

from datenstrecke.engine.checks import CheckResult
from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.history import KEPT, Build
from datenstrecke.engine.learning.model import ModelManifest
from datenstrecke.engine.learning.report import Report
from datenstrecke.engine.statistics import ColumnStats, statistics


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

    def checks_get(self, node: str, fingerprint: str) -> dict[str, CheckResult]:
        found = json.loads(self.read(f"{self.folder(node, fingerprint)}/checks.json") or "[]")
        return {item["key"]: CheckResult.model_validate(item) for item in found}

    def checks_put(self, node: str, fingerprint: str, results: list[CheckResult]) -> None:
        merged = self.checks_get(node, fingerprint) | {result.key: result for result in results}
        content = json.dumps([result.model_dump(mode="json") for result in merged.values()])
        self.write(f"{self.folder(node, fingerprint)}/checks.json", content.encode())

    def history_folder(self, environment: str) -> str:
        """What the builds of an environment measured. A name of a branch can have a slash."""
        return f"{self.root}/.history/{environment.replace('/', '__')}"

    def history_file(self, environment: str, manifest: Manifest) -> str:
        """The files of a dataset sort by the time of the build."""
        folder = f"{self.history_folder(environment)}/{manifest.node}"
        return f"{folder}/{manifest.created_at:%Y%m%dT%H%M%S%f}-{manifest.fingerprint}.json"

    def history_get(self, environment: str, manifest: Manifest, builds: int) -> list[Build]:
        """The last builds that became current in an environment before a snapshot, the newest last."""
        own = self.history_file(environment, manifest)
        files = [file for file in sorted(self.files.glob(f"{own.rsplit('/', 1)[0]}/*.json")) if file < own][-builds:]
        found = self.files.cat(files) if files else {}
        return [Build.model_validate_json(found[file]) for file in files]

    def history_put(self, environment: str, manifest: Manifest) -> None:
        """Remember what a build measured, also once its snapshot is deleted."""
        if manifest.output:
            file = self.history_file(environment, manifest)
            measured = Build.of(manifest.output.rows, manifest.output.columns)
            self.write(file, measured.model_dump_json().encode())
            for old in sorted(self.files.glob(f"{file.rsplit('/', 1)[0]}/*.json"))[:-KEPT]:
                self.delete(old)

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
