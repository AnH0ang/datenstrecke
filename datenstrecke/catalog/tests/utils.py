import polars as pl

from datenstrecke.flows.services.checks import check_run
from datenstrecke.integrations.store import store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Pointer

READS = """\
datasets:
  sales:
    dataset: shop/totals

transforms:
  biggest:
    type: query
    inputs: {data: sales}
    outputs: {data: top}
    ops:
      - sort: [amount desc]
"""


def commit(slug: str, text: str, path: str = "flows/main.yaml", branch: str = "main") -> None:
    """What stands on a branch afterwards, as publishing one would do it."""
    repositories.commit_write(folder_of(slug), branch, {path: text}, "Edit", "Olga", "owner@example.com")


def shared(slug: str, name: str, value: str) -> None:
    """Share a dataset that has an entry in the flow of a project."""
    flow = repositories.file_read(folder_of(slug), "main", "flows/main.yaml")[0]
    assert f"\n  {name}:\n" in flow
    commit(slug, flow.replace(f"\n  {name}:\n", f"\n  {name}:\n    shared: {value}\n"))


def rows(project, dataset: str, environment: str = "prod") -> pl.DataFrame:
    pointer = Pointer.objects.get(project=project, node=dataset, environment=environment)
    store = store_open(project.folder)
    manifest = store.manifest_get(dataset, pointer.fingerprint)
    assert manifest
    return store.scan(manifest).collect()


def problems(project, **options) -> list[str]:
    found = check_run(project=project, environment="prod", overrides=options)
    return [item["message"] for item in found["diagnostics"]]
