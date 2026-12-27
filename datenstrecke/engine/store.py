"""Immutable snapshots on an fsspec URL. A snapshot exists once its manifest exists."""

import json
from datetime import UTC, datetime
from typing import Any

import fsspec
import polars as pl
from pydantic import BaseModel, Field

from datenstrecke.engine.checks import CheckResult
from datenstrecke.engine.data import Kind
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.tracking import ModelManifest
from datenstrecke.engine.transforms.base import Report

HISTOGRAM = 20
TOP = 10
EXACT_DISTINCT = 1_000_000


class Bin(BaseModel):
    label: str
    count: int


class ColumnStats(BaseModel):
    name: str
    type: str
    nulls: int
    distinct: int | None = None
    min: str | float | None = None
    max: str | float | None = None
    mean: float | None = None
    histogram: list[Bin] = []


class Output(BaseModel):
    file: str
    rows: int
    size: int
    columns: list[ColumnStats]


class Parts(BaseModel):
    """What a fingerprint is made of, kept so that a stale step can say what changed. Inputs are data nodes."""

    definition: str = ""
    variables: dict[str, str] = {}
    inputs: dict[str, str] = {}
    source: str = ""
    code: str = ""
    lock: str = ""


METRICS = ("roc_auc", "average_precision", "f1", "accuracy", "log_loss", "rmse", "mae", "r2")


def metrics_order(metrics: dict[str, float], main: str = "") -> dict[str, float]:
    """The main metric first, then the usual ones. A JSON column does not keep an order."""
    first = [name for name in (main, *METRICS) if name in metrics]
    return {name: metrics[name] for name in dict.fromkeys([*first, *sorted(metrics)])}


class Manifest(BaseModel):
    """One snapshot of a data node."""

    node: str
    kind: Kind = "dataset"
    transform: str = ""
    """What wrote it. Empty for a data node that was read from its connection."""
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

    def schema_of(self) -> dict[str, str]:
        return {column.name: column.type for column in self.output.columns} if self.output else {}


class Store:
    def __init__(self, url: str, project: str) -> None:
        self.url = url.rstrip("/")
        self.project = project
        self.files, self.base = fsspec.core.url_to_fs(self.url)
        self.remote = "://" in self.url and not self.url.startswith("file://")

    def folder(self, node: str, fingerprint: str) -> str:
        return f"{self.base.rstrip('/')}/{self.project}/{node}/{fingerprint}"

    def location(self, path: str) -> str:
        """A path as Polars wants it: with its scheme for a bucket, plain for a disk."""
        return self.files.unstrip_protocol(path) if self.remote else path

    def read_json(self, path: str) -> Any | None:
        try:
            with self.files.open(path, "rb") as file:
                return json.loads(file.read())
        except FileNotFoundError:
            return None

    def write_json(self, path: str, value: Any) -> None:
        self.files.makedirs(path.rsplit("/", 1)[0], exist_ok=True)
        with self.files.open(path, "wb") as file:
            file.write(json.dumps(value).encode())

    def manifest_get(self, node: str, fingerprint: str) -> Manifest | None:
        found = self.read_json(f"{self.folder(node, fingerprint)}/manifest.json")
        return Manifest.model_validate(found) if found else None

    def manifest_put(self, manifest: Manifest) -> None:
        path = f"{self.folder(manifest.node, manifest.fingerprint)}/manifest.json"
        self.write_json(path, manifest.model_dump(mode="json"))

    def checks_get(self, node: str, fingerprint: str) -> dict[str, CheckResult]:
        found = self.read_json(f"{self.folder(node, fingerprint)}/checks.json") or []
        return {item["key"]: CheckResult.model_validate(item) for item in found}

    def checks_put(self, node: str, fingerprint: str, results: list[CheckResult]) -> None:
        merged = {**self.checks_get(node, fingerprint), **{result.key: result for result in results}}
        path = f"{self.folder(node, fingerprint)}/checks.json"
        self.write_json(path, [result.model_dump(mode="json") for result in merged.values()])

    def scan(self, manifest: Manifest) -> pl.LazyFrame:
        if manifest.output is None:
            raise StepError(f"{manifest.node} is a {manifest.kind} and has no rows")
        path = f"{self.folder(manifest.node, manifest.fingerprint)}/{manifest.output.file}"
        return pl.scan_parquet(self.location(path))

    def write(self, node: str, fingerprint: str, frame: pl.LazyFrame, attempt: str) -> Output:
        folder = self.folder(node, fingerprint)
        self.files.makedirs(folder, exist_ok=True)
        file = f"data-{attempt}.parquet"
        location = self.location(f"{folder}/{file}")
        frame.sink_parquet(location)
        written = pl.scan_parquet(location)
        rows = written.select(pl.len()).collect().item()
        size = self.files.size(f"{folder}/{file}") or 0
        return Output(file=file, rows=rows, size=size, columns=statistics(written, rows))

    def delete(self, node: str, fingerprint: str) -> None:
        folder = self.folder(node, fingerprint)
        if self.files.exists(folder):
            self.files.rm(folder, recursive=True)


def scalar(value: Any) -> str | float | None:
    if value is None or isinstance(value, float):
        return value
    return float(value) if isinstance(value, int) and not isinstance(value, bool) else str(value)


def statistics(frame: pl.LazyFrame, rows: int) -> list[ColumnStats]:
    """Exact statistics of a snapshot: one scan for the numbers and one for the histograms."""
    schema = frame.collect_schema()
    wanted: list[pl.Expr] = []
    for name, dtype in schema.items():
        column = pl.col(name)
        wanted.append(column.null_count().alias(f"{name}|nulls"))
        if not dtype.is_nested():
            distinct = column.n_unique() if rows <= EXACT_DISTINCT else column.approx_n_unique()
            wanted.append(distinct.alias(f"{name}|distinct"))
        if dtype.is_numeric() or dtype.is_temporal() or dtype == pl.String:
            wanted += [column.min().alias(f"{name}|min"), column.max().alias(f"{name}|max")]
        if dtype.is_numeric():
            wanted.append(column.mean().alias(f"{name}|mean"))
    values = frame.select(wanted).collect(engine="streaming").row(0, named=True) if wanted else {}
    return [
        ColumnStats(
            name=name,
            type=str(dtype),
            nulls=values[f"{name}|nulls"],
            distinct=values.get(f"{name}|distinct"),
            min=scalar(values.get(f"{name}|min")),
            max=scalar(values.get(f"{name}|max")),
            mean=scalar(values.get(f"{name}|mean")),  # type: ignore[arg-type]
            histogram=histogram(frame, name, dtype, values.get(f"{name}|min"), values.get(f"{name}|max")),
        )
        for name, dtype in schema.items()
    ]


def histogram(frame: pl.LazyFrame, name: str, dtype: pl.DataType, low: Any, high: Any) -> list[Bin]:
    """Equal-width bins for numbers and times, the most frequent values for text."""
    column = pl.col(name)
    if dtype.is_nested() or dtype == pl.Binary:
        return []
    if not (dtype.is_numeric() or dtype.is_temporal()):
        counts = (
            frame.filter(column.is_not_null())
            .group_by(column.cast(pl.String).alias("label"))
            .len("count")
            .sort(["count", "label"], descending=[True, False])
            .limit(TOP)
            .collect()
        )
        return [Bin(label=row["label"], count=row["count"]) for row in counts.iter_rows(named=True)]
    ends = pl.Series([low, high], dtype=dtype).to_physical().to_list()
    if ends[0] is None or ends[0] != ends[0] or float(ends[0]) == float(ends[1]):
        return []
    start, width = float(ends[0]), (float(ends[1]) - float(ends[0])) / HISTOGRAM
    place = ((column.to_physical().cast(pl.Float64) - start) / width).floor().clip(0, HISTOGRAM - 1).cast(pl.Int32)
    counts = dict(frame.select(place.alias("bin")).drop_nulls().group_by("bin").len().collect().iter_rows())

    def label(index: int) -> str:
        value = start + index * width
        if dtype.is_temporal():
            return str(pl.select(pl.lit(round(value)).cast(physical_of(dtype)).cast(dtype)).item())
        return f"{value:.4g}"

    return [Bin(label=label(index), count=counts.get(index, 0)) for index in range(HISTOGRAM)]


def physical_of(dtype: pl.DataType) -> pl.DataType:
    return pl.Int32() if dtype == pl.Date else pl.Int64()
