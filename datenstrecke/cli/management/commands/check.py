import sys
from typing import Any

from datenstrecke.cli.base_workspace import BaseWorkspaceCommand
from datenstrecke.flows.check import project_check
from datenstrecke.flows.flow import flow_files
from datenstrecke.reports.loading import report_files


class Command(BaseWorkspaceCommand):
    help = "Validate files, references, expressions and derived schemas, without reading data."

    def handle(self, *args: Any, **options: Any) -> None:
        workspace = self.opened(options)
        diagnostics = project_check(workspace).diagnostics
        for item in diagnostics:
            self.stdout.write(item.shown())
        if any(item.severity == "error" for item in diagnostics):
            sys.exit(2)
        found = workspace.project
        flows, reports = len(flow_files(found.files)), len(report_files(found.files))
        more = f", and {reports} reports" if reports else ""
        self.stdout.write(
            f"ok     {len(found.datasets)} datasets and {len(found.transforms)} transforms in {flows} flows{more}"
        )
