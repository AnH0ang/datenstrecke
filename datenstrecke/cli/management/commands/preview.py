from typing import Any

import polars as pl
from django.core.management.base import CommandError, CommandParser

from datenstrecke.cli.base_workspace import BaseWorkspaceCommand
from datenstrecke.runs.plan import plan_create


class Command(BaseWorkspaceCommand):
    help = "Print the first rows of a dataset. What it reads is cut at 100,000 rows."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("dataset")
        parser.add_argument("--rows", type=int, default=10)
        super().add_arguments(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        dataset, rows = options["dataset"], options["rows"]
        workspace = self.valid(options)
        if dataset not in workspace.project.datasets:
            raise CommandError(f"No dataset {dataset}")
        planned = plan_create(workspace, [dataset]).fingerprints()
        frame = workspace.under(planned, limit=100_000, preview=True).frame(dataset)
        with pl.Config(tbl_rows=rows, tbl_cols=-1):
            self.stdout.write(str(frame.head(rows).collect()))
