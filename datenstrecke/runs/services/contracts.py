"""What others count on: a dataset that is certified, or shared with other projects, keeps its columns, unless a second
person agrees that it does not."""

from dataclasses import dataclass, field
from typing import Any

from django.utils.translation import gettext_noop as _

from datenstrecke.catalog.selectors.sharing import reader_list
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.project import Project as Definition
from datenstrecke.flows.services import task_run
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, Project, environment_of
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.selectors.snapshots import snapshot_current


@dataclass(frozen=True)
class Promise:
    """Why others count on a dataset."""

    certified: bool = True
    readers: tuple[str, ...] = ()
    """The projects that read it, of those that it is shared with."""

    @property
    def words(self) -> str:
        shared = f"read by {' and '.join(self.readers)}" if self.readers else "shared with other projects"
        if not self.certified:
            return f"is {shared}"
        return f"is certified and {shared}," if self.readers else "is certified"


@dataclass(frozen=True)
class Breach:
    """A column that a dataset loses although others count on it, or that gets another type."""

    dataset: str
    column: str = ""
    """Empty when the dataset itself is gone, or no longer a table, or no longer shared."""
    before: str = ""
    after: str = ""
    """The type that it gets. Empty when the column is gone."""
    promise: Promise = Promise()
    unshared: bool = False
    """Whether the dataset stays, and its readers may no longer read it."""

    @property
    def text(self) -> str:
        words = f"{self.dataset} {self.promise.words}"
        if self.unshared:
            return f"{words} and would no longer be shared with {'it' if len(self.promise.readers) == 1 else 'them'}"
        if not self.column:
            return f"{words} and goes away"
        if self.after:
            return f"{words.rstrip(',')}, and its column {self.column} changes from {self.before} to {self.after}"
        return f"{words} and loses the column {self.column}"


@dataclass(frozen=True)
class Contract:
    """What a branch does to the datasets that are certified on `main`, or shared with other projects there."""

    breaches: list[Breach] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    """Datasets whose new columns nobody can tell before the branch has built them."""
    promises: dict[str, Promise] = field(default_factory=dict, compare=False)

    def texts(self, branch: str) -> list[str]:
        """What is wrong, for the person who wants to publish."""
        unknown = f"and nobody can tell whether it keeps its columns before {branch} has built it"
        return [
            *(breach.text for breach in self.breaches),
            *(f"{name} {self.promises[name].words.rstrip(',')}, {unknown}" for name in self.unknown),
        ]


def promises_get(*, project: Project, definition: Definition) -> dict[str, Promise]:
    """The datasets on `main` that others count on. A shared one is meant for somebody, also before anybody reads it."""
    readers: dict[str, dict[str, None]] = {}
    if any(dataset.shared for dataset in definition.datasets.values()):
        for reader in reader_list(project=project):
            readers.setdefault(reader.dataset, {})[reader.project] = None
    return {
        name: Promise(certified=dataset.trust == "certified", readers=tuple(readers.get(name, {})))
        for name, dataset in definition.datasets.items()
        if dataset.trust == "certified" or dataset.shared
    }


def readers_lost(*, coming: Definition, promises: dict[str, Promise]) -> list[Breach]:
    """The projects that read something now and would no longer be allowed to."""
    found = []
    for name, promise in promises.items():
        spec = coming.datasets.get(name)
        lost = tuple(reader for reader in promise.readers if spec and not spec.shared_with(reader))
        if lost:
            found.append(Breach(name, promise=Promise(certified=False, readers=lost), unshared=True))
    return found


def contract_get(*, project: Project, branch: str) -> Contract:
    """What publishing a branch would do to the datasets that others count on."""
    found = next((item for item in repositories.branch_list(project.folder) if item.name == branch), None)
    if found is None or branch == MAIN:
        raise ApplicationError(_("No branch {branch}"), code="unknown_ref", values={"branch": branch})
    if found.behind:
        # What is new on `main` would look like something that the branch takes away.
        raise ApplicationError(_("main has newer commits. Update the branch first"), code="behind_main")
    if errors := definition_get(project=project, ref=found.commit.id).errors:
        # A broken transform writes nothing, so everything behind it would look as if it were gone.
        raise ApplicationError(f"{errors[0].file}:{errors[0].line}: {errors[0].message}", code="invalid_definition")
    return contract_check(project=project, branch=branch, commit=found.commit.id)


def contract_check(*, project: Project, branch: str, commit: str, checked: dict[str, Any] | None = None) -> Contract:
    """Compare the columns of what others count on, as `main` says, with the ones that a commit of a branch gives in
    `prod`.

    What the branch says about its own certifications does not count. `checked` is the check of the commit in `prod`,
    if the caller has it already.
    """
    today, coming = definition_get(project=project, ref=MAIN), definition_get(project=project, ref=commit)
    promises = promises_get(project=project, definition=today)
    gone = [name for name in promises if coming.kinds.get(name) != today.kinds[name]]
    touched = [
        name
        for name in promises
        if name not in gone and today.kinds[name] == "table" and recipe(today, name) != recipe(coming, name)
    ]
    lost = [Breach(name, promise=promises[name]) for name in gone]
    contract = Contract([*lost, *readers_lost(coming=coming, promises=promises)], promises=promises)
    if not touched:
        # Most branches end here, without a question to a worker.
        return contract
    before = task_run(project=project, environment=PROD, task="inspect")["schemas"]
    checked = checked or task_run(project=project, environment=PROD, commit=commit, task="inspect")
    unsure, schemas = guessed(checked, today, coming), dict(checked["schemas"])
    if unsure & {*touched}:
        # The branch may have built what the check cannot tell.
        built = task_run(project=project, environment=environment_of(branch), commit=commit, task="inspect")
        schemas |= {name: built["schemas"].get(name) for name in unsure}
        unsure = guessed(built, today, coming)
    for name in touched:
        old = before.get(name) or columns_current(project=project, node=name)
        new = None if name in unsure else schemas.get(name)
        if old and new is None:
            contract.unknown.append(name)
        elif new is not None:
            contract.breaches.extend(
                Breach(name, column, kind, new.get(column, ""), promises[name])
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
