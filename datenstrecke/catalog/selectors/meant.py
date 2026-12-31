"""Which snapshots of a shared dataset are meant for a reader.

Sharing is written down in a file, and the snapshot in `prod` can be older than that. Its rows may be from before
somebody has taken out what the reader must not see.
"""

import json
from collections.abc import Mapping
from functools import lru_cache
from typing import Any

from datenstrecke.catalog.selectors.offers import sharing_read
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.core.expressions import variables_in
from datenstrecke.core.hashing import short
from datenstrecke.flows.loading import project_load
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD
from datenstrecke.runs.fingerprint import definition_of
from datenstrecke.runs.models import NodeExecution, Snapshot


def snapshot_meant(snapshot: Snapshot, *, path: str, reader: str) -> bool:
    """Whether the definition of a snapshot has stood on `main` since the dataset is shared with a reader, or a build
    of `prod` has found it current since then.

    So a new definition stops nobody who could read the one before, and somebody who is new waits for its first build.
    """
    slug, _, name = path.partition("/")
    run, folder, shared_at = snapshot.run, snapshot.project.folder, []
    params = json.dumps(run.params if run else {}, sort_keys=True)
    # A run builds what `main` was when it started. Git counts in whole seconds.
    asked = (min(snapshot.built_at, run.created_at) if run else snapshot.built_at).replace(microsecond=0)
    try:
        made = definitions_read(folder, snapshot.commit, snapshot.environment, params).get(name)
    except ApplicationError:
        made = None
    for commit in repositories.commit_list_past(folder, MAIN):
        offer = sharing_read(folder, commit.id).offers.get(name)
        if offer is None or not offer.spec.shared_with(reader):
            break
        if made and definitions_read(folder, commit.id, PROD, params).get(name) == made:
            return True
        shared_at.append(commit.id)
        if commit.created_at < asked:
            break
    # The files that it was first built from can be from a version that nobody reads any more.
    built = NodeExecution.objects.filter(
        run__project__slug=slug,
        run__environment=PROD,
        run__commit__in=shared_at,
        fingerprint=snapshot.fingerprint,
        outputs__contains=[name],
        status__in=[NodeExecution.Status.BUILT, NodeExecution.Status.REUSED],
    )
    return built.exists()


@lru_cache(maxsize=512)
def definitions_read(folder: str, commit: str, environment: str, params: str) -> Mapping[str, str]:
    """What the rows of each dataset are made by at a commit, as a hash: its step and every step before it.

    `params` are the parameters that a run was given, as JSON. A project with errors has no datasets here.
    """
    project = project_load(repositories.files_read(folder, commit))
    if project.errors:
        return {}
    known: dict[str, Any] = {}
    if manifest := project.manifest:
        given = {name: value for name, value in json.loads(params).items() if name in manifest.params}
        try:
            known = manifest.values(environment, given)
        except ValueError:
            # The parameter was of another type then.
            return {}
    found: dict[str, str] = {}
    for step in project.order:
        definition, code = definition_of(project, step)
        variables = variables_in(definition)
        used = {name: str(value) for name, value in known.items() if f"params.{name}" in variables}
        inputs = {dataset: found[dataset] for dataset in project.needs[step]}
        made = short([definition, code and [code, project.lock_hash], used, inputs])
        found.update(dict.fromkeys(project.outputs(step), made))
    return found
