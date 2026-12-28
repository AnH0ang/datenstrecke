"""What the labels of datasets mean for the ones that read them."""

from collections.abc import Iterator

from datenstrecke.engine.diagnostic import Diagnostic
from datenstrecke.engine.errors import suggest
from datenstrecke.engine.project import Project


def catalog_diagnostics(project: Project) -> Iterator[Diagnostic]:
    """Warns where something reads a deprecated dataset, and where the replacement does not exist."""
    deprecated = {name: spec for name, spec in project.datasets.items() if spec.trust == "deprecated"}
    for name, spec in deprecated.items():
        if spec.instead == name:
            message = f"{name} cannot be the replacement of itself"
            yield project.diagnostic(name, message, "instead", severity="warning")
        elif spec.instead and spec.instead not in project.datasets:
            message = f"No dataset {spec.instead}{suggest(spec.instead, project.datasets)}"
            yield project.diagnostic(name, message, "instead", severity="warning", code="unknown_node")
    for reader, field, read in readers(project):
        if message := deprecation(project, read):
            instead = deprecated[read].instead
            if instead and project.step_of(instead) == reader:
                # It makes the replacement out of the old one.
                continue
            yield project.diagnostic(reader, message, field, severity="warning", code="deprecated")


def deprecation(project: Project, dataset: str) -> str:
    """What to tell whoever reads a dataset that is deprecated. Empty for any other one."""
    spec = project.datasets.get(dataset)
    if spec is None or spec.trust != "deprecated":
        return ""
    return f"{dataset} is deprecated{f'. Use {spec.instead} instead' if spec.instead else ''}"


def readers(project: Project) -> Iterator[tuple[str, str, str]]:
    """Everything that reads a dataset: the node, the field that names the dataset, and the dataset."""
    for name, transform in project.transforms.items():
        for port, dataset in transform.inputs.items():
            yield name, f"inputs.{port}", dataset
    for name, spec in project.datasets.items():
        for index, check in enumerate(spec.checks):
            if against := check.reference():
                field = "dataset" if check.waits else "against"
                yield name, f"checks.{index}.{check.tag()}.{field}", against
