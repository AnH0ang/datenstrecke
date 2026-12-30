from dataclasses import dataclass

from datenstrecke.projects.models import PROD, Project, branch_of
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.models import Pointer, Snapshot


@dataclass(frozen=True)
class ColumnChange:
    """A column that only one of two snapshots has, or that has another type in each. Empty is a missing column."""

    name: str
    before: str
    after: str


@dataclass(frozen=True)
class DataChange:
    """A table whose current snapshot is another one than in `prod`."""

    node: str
    before: Snapshot | None
    """The one of `prod`. None for a table that is new."""
    after: Snapshot

    @property
    def columns(self) -> list[ColumnChange]:
        """What is different in the schema. A new table has nothing to be different from."""
        if self.before is None:
            return []
        before, after = ({item.name: item.type for item in part.columns} for part in (self.before, self.after))
        return [
            ColumnChange(name=name, before=before.get(name, ""), after=after.get(name, ""))
            for name in dict.fromkeys([*after, *before])
            if before.get(name) != after.get(name)
        ]


def data_change_list(*, project: Project, environment: str) -> list[DataChange]:
    """The tables of an environment that hold something else than in `prod`. Reads no rows."""
    definition = definition_get(project=project, ref=branch_of(environment))
    pointers = Pointer.objects.filter(project=project, snapshot__kind=Snapshot.Kind.TABLE).select_related("snapshot")
    here, prod = (
        {pointer.node: pointer.snapshot for pointer in pointers.filter(environment=name)}
        for name in (environment, PROD)
    )
    return [
        DataChange(node=name, before=prod.get(name), after=here[name])
        for name in definition.datasets
        if name in here and (name not in prod or prod[name].id != here[name].id)
    ]
