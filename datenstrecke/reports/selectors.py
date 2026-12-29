from dataclasses import dataclass

from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.projects.models import MAIN, Project, branch_of
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.reports.loading import reports_load


@dataclass(frozen=True)
class ReportRow:
    """A report without its numbers."""

    name: str
    file: str
    title: str
    description: str
    viewers: bool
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
