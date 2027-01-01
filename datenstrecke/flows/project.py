"""A project as a graph: datasets, and the transforms that read and write them."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Any, Literal, NamedTuple

from datenstrecke.core.diagnostic import Diagnostic
from datenstrecke.core.documents import place
from datenstrecke.core.hashing import digest
from datenstrecke.core.kinds import Kind
from datenstrecke.flows.dataset import Dataset
from datenstrecke.flows.flow import MANIFEST, Manifest
from datenstrecke.flows.note import Note
from datenstrecke.steps.function import StepFunction, steps_describe
from datenstrecke.transforms import BaseLazyTransform, BaseTransform, Signature


class Entry(NamedTuple):
    """Where a node is written down."""

    file: str
    section: Literal["datasets", "transforms"]


@dataclass
class Project:
    files: Mapping[str, str]
    manifest: Manifest | None = None
    datasets: dict[str, Dataset] = field(default_factory=dict)
    """Every dataset: the ones with an entry, and the ones that only the outputs of a transform name."""
    transforms: dict[str, BaseTransform] = field(default_factory=dict)
    begun: dict[str, BaseTransform] = field(default_factory=dict)
    """Queries with a broken op, up to that op. They are no part of the graph, and only show what reaches the error."""
    notes: dict[str, dict[str, Note]] = field(default_factory=dict)
    """The notes of each flow file, by name."""
    entries: dict[str, Entry] = field(default_factory=dict)
    """Every name with an entry, also a broken one."""
    documents: dict[str, Any] = field(default_factory=dict)
    """The parsed files. Other projects share them, so they are only read."""
    diagnostics: list[Diagnostic] = field(default_factory=list)
    root: Path | None = None

    @property
    def errors(self) -> list[Diagnostic]:
        return [item for item in self.diagnostics if item.severity == "error"]

    def resumed(self, name: str) -> "Project":
        """The project with a begun query in its place."""
        query = self.begun[name]
        written = {dataset: Dataset() for dataset in query.outputs.values()}
        return replace(self, transforms={**self.transforms, name: query}, datasets={**written, **self.datasets})

    # -------------------------------------------------------------- what a dataset is

    @cached_property
    def origins(self) -> dict[str, tuple[str, str]]:
        """Dataset to the transform that writes it, and through which port. The first writer counts."""
        found: dict[str, tuple[str, str]] = {}
        for name, transform in self.transforms.items():
            for port, dataset in transform.outputs.items():
                found.setdefault(dataset, (name, port))
        return found

    @cached_property
    def functions(self) -> dict[str, StepFunction]:
        """The Python functions of the project, by reference."""
        return steps_describe(self.files)

    @cached_property
    def scripts(self) -> set[str]:
        """The Python code that stands in the flows."""
        return {script for transform in self.transforms.values() for script in transform.scripts()}

    @cached_property
    def signatures(self) -> dict[str, Signature]:
        return {name: transform.signature(self.functions) for name, transform in self.transforms.items()}

    @cached_property
    def kinds(self) -> dict[str, Kind]:
        """What every dataset holds, as far as the definitions tell."""
        found: dict[str, Kind] = dict.fromkeys(self.datasets, "table")
        for dataset, (name, port) in self.origins.items():
            found[dataset] = (self.signatures[name].outputs or {}).get(port, "table")
        return found

    def stored(self, dataset: str) -> bool:
        """Whether a dataset keeps a snapshot."""
        spec = self.datasets[dataset]
        if dataset not in self.origins:
            # Files are scanned in place. A database is read once per build, so every reader sees the same rows.
            in_place = spec.path is not None or spec.values is not None or spec.dataset is not None
            return spec.stored if spec.stored is not None else spec.incremental or not in_place
        # Only a plan can be read through. What runs, a model and what lives outside the store are kept.
        plan = (
            isinstance(self.transforms[self.origins[dataset][0]], BaseLazyTransform) and self.kinds[dataset] == "table"
        )
        return spec.stored is not False or spec.external or not plan

    def snapshots_behind(self, dataset: str) -> set[str]:
        """The datasets whose snapshots hold its rows: its own, or the ones that it is read through."""
        if dataset not in self.datasets:
            return set()
        if self.stored(dataset):
            return {dataset}
        read = self.transforms[self.step_of(dataset)].inputs.values() if dataset in self.origins else []
        return {name for need in read for name in self.snapshots_behind(need)}

    # -------------------------------------------------------------- the graph of steps

    def step_of(self, dataset: str) -> str:
        """The step that brings a dataset up to date: the transform that writes it, or its own read."""
        return self.origins[dataset][0] if dataset in self.origins else dataset

    def outputs(self, step: str) -> list[str]:
        """The datasets of a step."""
        return list(self.transforms[step].outputs.values()) if step in self.transforms else [step]

    def learned(self, step: str) -> str:
        """The dataset that a model learns from: the input `data`, or else the first table."""
        inputs = self.transforms[step].inputs
        return inputs.get("data") or next((name for name in inputs.values() if self.kinds[name] == "table"), "")

    def type_of(self, step: str) -> str:
        """The type of a transform, or `input` for a dataset that is read from its connection."""
        return self.transforms[step].type if step in self.transforms else "input"

    def explicit(self, step: str) -> bool:
        return step in self.transforms and self.transforms[step].explicit

    def enabled(self, step: str) -> bool:
        return step not in self.transforms or self.transforms[step].enabled

    @cached_property
    def edges(self) -> dict[str, list[str]]:
        """Step to the steps it reads from."""
        found: dict[str, list[str]] = {name: [] for name in self.datasets if name not in self.origins}
        for name in self.transforms:
            found[name] = list(dict.fromkeys(self.step_of(dataset) for dataset in self.needs[name]))
        return found

    @cached_property
    def awaited(self) -> dict[str, list[str]]:
        """Step to the steps that the checks of its datasets wait for."""
        found: dict[str, list[str]] = {}
        for name, dataset in self.datasets.items():
            for reference in [check.reference() for check in dataset.checks if check.waits]:
                if reference in self.datasets and reference != name and reference not in self.descendants(name):
                    found.setdefault(self.step_of(name), []).append(self.step_of(reference))
        return found

    @cached_property
    def order(self) -> list[str]:
        """Every step after the steps it reads from, and after the ones that its checks wait for."""
        before = {step: [*needs, *self.awaited.get(step, [])] for step, needs in self.edges.items()}
        return list(TopologicalSorter(before).static_order())

    # -------------------------------------------------------------- the graph of nodes

    @cached_property
    def needs(self) -> dict[str, list[str]]:
        """Every node to what it comes from: a transform to its inputs, a dataset to its transform."""
        found = {name: [self.origins[name][0]] if name in self.origins else [] for name in self.datasets}
        for name, transform in self.transforms.items():
            found[name] = [dataset for dataset in dict.fromkeys(transform.inputs.values()) if dataset in self.datasets]
        return found

    def ancestors(self, name: str) -> set[str]:
        """Everything that a node comes from, datasets and transforms alike."""
        return reached(name, self.needs)

    @cached_property
    def readers(self) -> dict[str, list[str]]:
        """Every node to what is made from it, which is `needs` the other way round."""
        found: dict[str, list[str]] = {}
        for node, needs in self.needs.items():
            for need in needs:
                found.setdefault(need, []).append(node)
        return found

    def descendants(self, name: str) -> set[str]:
        """Everything that comes from a node."""
        return reached(name, self.readers)

    # -------------------------------------------------------------- where things are written

    @cached_property
    def lock_hash(self) -> str:
        return digest(self.files.get("uv.lock", ""))

    def file_of(self, node: str) -> str:
        if node in self.entries:
            return self.entries[node].file
        return self.file_of(self.origins[node][0]) if node in self.origins else ""

    def diagnostic(self, node: str, message: str, field: str = "", **values: Any) -> Diagnostic:
        """A diagnostic with its file and line. A dataset without an entry points at the output that names it."""
        if node in self.entries:
            path = (
                self.entries[node].section,
                node,
                *(int(part) if part.isdigit() else part for part in field.split(".")),
            )
        else:
            transform, port = self.origins[node]
            path = ("transforms", transform, "outputs", port)
        file = self.file_of(node)
        line = place(self.documents[file], path)[0]
        return Diagnostic(message=message, file=file, node=node, field=field, line=line, **values)

    def diagnostic_manifest(self, path: tuple[Any, ...], message: str, **values: Any) -> Diagnostic:
        line, shown = place(self.documents[MANIFEST], path)
        return Diagnostic(message=message, file=MANIFEST, field=shown, line=line, **values)


def reached(start: str, following: Mapping[str, list[str]]) -> set[str]:
    """Everything that can be reached from a node, without the node."""
    found: set[str] = set()
    pending = list(following.get(start, []))
    while pending:
        name = pending.pop()
        if name not in found:
            found.add(name)
            pending += following.get(name, [])
    return found
