from abc import ABC

from pydantic import NonNegativeFloat

from datenstrecke.checks.unique import UniqueKey
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.messages import column_missing
from datenstrecke.explorations.types.base import BaseExploration
from datenstrecke.explorations.types.pair import ROWS, Pair
from datenstrecke.flows.dataset import Dataset
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.manifest import Manifest, Output
from datenstrecke.snapshots.statistics import EXACT


class BaseComparison(BaseExploration, ABC):
    """Two snapshots of a dataset, by their fingerprints. Neither has to be the current one."""

    before: str
    after: str
    keys: list[str] | None = None
    """The columns that name a row. None finds them, and an empty list compares no rows."""
    tolerance: NonNegativeFloat = 0
    """How far apart two floating-point numbers may be and still count as equal."""

    def manifests(self, workspace: Workspace) -> tuple[Manifest, Manifest]:
        self.kind_check(workspace)
        return self.manifest(workspace, self.before), self.manifest(workspace, self.after)

    def pair(self, workspace: Workspace) -> Pair | None:
        """The rows of both snapshots side by side. None if nothing is known that names a row."""
        old, new = self.manifests(workspace)
        before, after = workspace.store.scan(old), workspace.store.scan(new)
        assert old.output
        assert new.output
        keys = self.keys
        if keys is None:
            keys = keys_find(workspace.project.datasets[self.node], old.output, new.output)
        for schema in (before.collect_schema(), after.collect_schema()):
            for key in keys:
                if key not in schema:
                    raise DefinitionError(column_missing(key, schema))
                if schema[key].is_nested():
                    raise DefinitionError(f"{key} is of the type {schema[key]}, which cannot name a row")
        if not keys:
            return None
        pair = Pair(before, after, keys, self.tolerance, parts=max(old.output.rows, new.output.rows) // ROWS + 1)
        for frame, fingerprint in ((before, self.before), (after, self.after)):
            repeated = pair.repeated(frame)
            if repeated and self.keys is None:
                return None
            if repeated:
                rows = "row has" if repeated == 1 else "rows have"
                message = f"{', '.join(keys)} does not name a row: in {fingerprint}, {repeated:,} {rows} an earlier key"
                raise DefinitionError(message)
        return pair


def keys_find(dataset: Dataset, old: Output, new: Output) -> list[str]:
    """The columns of a `unique` check, the keys of a merge, or the first column without a value that comes twice."""
    # With a tolerance, some rows may have the key of another one.
    checked = [check.unique for check in dataset.checks if isinstance(check, UniqueKey) and not check.tolerance]
    single = [names_rows(output) for output in (old, new)]
    alone = [[column.name] for column in new.columns if all(column.name in names for names in single)]
    both = {column.name for column in old.columns} & {column.name for column in new.columns}
    return next((keys for keys in [*checked, dataset.keys, *alone] if keys and both.issuperset(keys)), [])


def names_rows(output: Output) -> set[str]:
    """The columns that have another value in every row, as far as the statistics tell. A measure is no name."""
    # Of many rows, the number of distinct values is an estimate, which is off by a percent or two.
    least = output.rows if output.rows <= EXACT else output.rows * 0.97
    return {
        column.name
        for column in output.columns
        if column.nulls == 0 and (column.distinct or 0) >= least and not column.type.startswith(("Float", "Decimal"))
    }
