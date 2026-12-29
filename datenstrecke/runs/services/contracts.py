"""What others count on: a certified dataset keeps its columns, unless a second person agrees that it does not."""

from dataclasses import dataclass, field
from typing import Any

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.project import Project as Definition
from datenstrecke.flows.services import task_run
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.selectors.snapshots import snapshot_current


@dataclass(frozen=True)
class Breach:
    """A column that a certified dataset loses, or that gets another type."""

    dataset: str
    column: str = ""
    """Empty when the dataset itself is gone, or no longer a table."""
    before: str = ""
    after: str = ""
    """The type that it gets. Empty when the column is gone."""

    @property
    def text(self) -> str:
        if not self.column:
            return f"{self.dataset} is certified and goes away"
        if self.after:
            return (
                f"{self.dataset} is certified, and its column {self.column} changes from {self.before} to {self.after}"
            )
        return f"{self.dataset} is certified and loses the column {self.column}"


@dataclass(frozen=True)
class Contract:
    """What a branch does to the datasets that are certified on `main`."""

    breaches: list[Breach] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    """Datasets whose new columns nobody can tell before the branch has built them."""

    def texts(self, branch: str) -> list[str]:
        """What is wrong, for the person who wants to publish."""
        unknown = f"is certified, and nobody can tell whether it keeps its columns before {branch} has built it"
        return [*(breach.text for breach in self.breaches), *(f"{name} {unknown}" for name in self.unknown)]


def contract_get(*, project: Project, branch: str) -> Contract:
    """What publishing a branch would do to the certified datasets."""
    found = next((item for item in repositories.branch_list(project.slug) if item.name == branch), None)
    if found is None or branch == MAIN:
        raise ApplicationError(f"No branch {branch}", code="unknown_ref")
    if found.behind:
        # What is new on `main` would look like something that the branch takes away.
        raise ApplicationError("main has newer commits. Update the branch first", code="behind_main")
    if errors := definition_get(project=project, ref=found.commit.id).errors:
        # A broken transform writes nothing, so everything behind it would look as if it were gone.
        message = f"{errors[0].file}:{errors[0].line}: {errors[0].message}"
        raise ApplicationError(message, code="invalid_definition")
    return contract_check(project=project, branch=branch, commit=found.commit.id)


def contract_check(*, project: Project, branch: str, commit: str, checked: dict[str, Any] | None = None) -> Contract:
    """Compare the columns of what is certified on `main` with the ones that a commit of a branch gives in `prod`.

    What the branch says about its own certifications does not count. `checked` is the check of the commit in `prod`,
    if the caller has it already.
    """
    today, coming = definition_get(project=project, ref=MAIN), definition_get(project=project, ref=commit)
    certified = [name for name, dataset in today.datasets.items() if dataset.trust == "certified"]
    gone = [name for name in certified if coming.kinds.get(name) != today.kinds[name]]
    touched = [
        name
        for name in certified
        if name not in gone and today.kinds[name] == "table" and recipe(today, name) != recipe(coming, name)
    ]
    contract = Contract(breaches=[Breach(name) for name in gone])
    if not touched:
        # Most branches end here, without a question to a worker.
        return contract
    before = task_run(project=project, environment=PROD, task="inspect")["schemas"]
    checked = checked or task_run(project=project, environment=PROD, commit=commit, task="inspect")
    unsure, schemas = guessed(checked, today, coming), dict(checked["schemas"])
    if unsure & {*touched}:
        # The branch may have built what the check cannot tell.
        built = task_run(project=project, environment=branch, commit=commit, task="inspect")
        schemas |= {name: built["schemas"].get(name) for name in unsure}
        unsure = guessed(built, today, coming)
    for name in touched:
        old = before.get(name) or columns_current(project=project, node=name)
        new = None if name in unsure else schemas.get(name)
        if old and new is None:
            contract.unknown.append(name)
        elif new is not None:
            contract.breaches.extend(
                Breach(name, column, kind, new.get(column, ""))
                for column, kind in old.items()
                if new.get(column) != kind
            )
    return contract


def recipe(definition: Definition, name: str) -> dict[str, Any]:
    """Everything that decides which columns a dataset has, up to its sources. The data itself is left out."""
    found: dict[str, Any] = {"params": definition.manifest.values(PROD, {}) if definition.manifest else {}}
    for node in {name, *definition.ancestors(name)}:
        if transform := definition.transforms.get(node):
            code = transform.code_hash(definition.files)
            found[node] = [transform.definition(), code, definition.lock_hash if code else ""]
        elif node not in definition.origins:
            found[node] = [definition.datasets[node].place, definition.datasets[node].values]
    return found


def guessed(checked: dict[str, Any], today: Definition, coming: Definition) -> set[str]:
    """Datasets whose columns the check only remembers from a build of an older definition, and what comes from them."""
    found: set[str] = set()
    for name in checked["remembered"]:
        step = checked["steps"].get(coming.step_of(name))
        current = step and step["action"] == "reuse" and step["settled"]
        if not current and (name not in today.datasets or recipe(today, name) != recipe(coming, name)):
            found |= {name, *coming.descendants(name)}
    return found


def columns_current(*, project: Project, node: str) -> dict[str, str]:
    """The columns that `prod` has, with their types, for a dataset that the check of `main` cannot tell anything of."""
    snapshot = snapshot_current(project=project, environment=PROD, node=node)
    return {column.name: column.type for column in snapshot.columns} if snapshot else {}
