from collections.abc import Iterable
from dataclasses import dataclass

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.explorations.types.statement import tables_named
from datenstrecke.flows.project import Project as Definition
from datenstrecke.projects.models import MAIN, PROD, Project, branch_of
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.reports.items.base_data import BaseDataItem
from datenstrecke.reports.loading import reports_load
from datenstrecke.reports.report import Report
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.selectors.snapshots import datasets_renewed


@dataclass(frozen=True)
class ReportRow:
    """A report without its numbers."""

    name: str
    file: str
    title: str
    description: str
    viewers: bool
    send_to: list[str]
    items: int
    problem: str
    """The first thing that is wrong with it."""


def report_list(*, project: Project, ref: str) -> list[ReportRow]:
    reports = reports_load(definition_get(project=project, ref=ref)).values()
    rows = [
        ReportRow(
            name=found.name,
            file=found.file,
            title=found.report.title if found.report else found.name,
            description=found.report.description if found.report else "",
            viewers=bool(found.report and found.report.viewers),
            send_to=found.report.send_to if found.report else [],
            items=len(found.report.items) if found.report else 0,
            problem=found.diagnostics[0].message if found.diagnostics else "",
        )
        for found in reports
    ]
    return sorted(rows, key=lambda row: row.title.lower())


def report_for_viewers(*, project: Project, environment: str, name: str) -> bool:
    """Whether people who may not see rows see the numbers of a report.

    Its author decides that in the file, and it counts only on `main`, which nobody changes without `flow:publish`. On
    a branch, anybody who may write flows could otherwise read rows through a report.
    """
    if branch_of(environment) != MAIN:
        return False
    found = reports_load(definition_get(project=project, ref=MAIN)).get(name)
    if found is None:
        raise NotFoundError(_("No report {name}"), values={"name": name})
    return bool(found.report and found.report.viewers)


def report_link(*, project: Project, name: str) -> str:
    """The page of a report in `prod`. Empty when the installation does not know its address."""
    return f"{settings.STUDIO_URL}/projects/{project.slug}/reports/{name}?env={PROD}" if settings.STUDIO_URL else ""


def report_datasets(*, report: Report, definition: Definition) -> set[str]:
    """What a report may show, by the names in it. The engine knows it for sure, because it reads the queries."""
    items = [item for item in report.items if isinstance(item, BaseDataItem)]
    return {
        name for item in items for name in ([item.dataset] if item.dataset else tables_named(definition, item.query))
    }


def report_renewed(*, datasets: Iterable[str], definition: Definition, run: Run) -> bool:
    """Whether a run has renewed data behind these datasets, and brought none of it only halfway."""
    behind = {name for dataset in datasets for name in definition.snapshots_behind(dataset)}
    status = NodeExecution.Status
    left = run.nodes.filter(status__in=[status.FAILED, status.SKIPPED])
    return bool(behind & datasets_renewed(run=run)) and not behind & {name for item in left for name in item.outputs}


def datasets_outdated(*, project: Project, definition: Definition, datasets: Iterable[str]) -> list[str]:
    """What is too old in `prod` of the data behind these datasets, each in a sentence."""
    behind = {name for dataset in datasets for name in definition.snapshots_behind(dataset)}
    now = timezone.now()
    states = node_state_list(project=project, environment=PROD, definition=definition, now=now)
    return [
        f"{state.node} is too old: it was built on {state.snapshot.built_at:%Y-%m-%d at %H:%M} UTC, "
        f"and may get {state.max_age} old"
        for state in states
        if state.outdated and state.snapshot and state.node in behind
    ]
