from typing import Any

from django.core.management.base import CommandError, CommandParser

from datenstrecke.cli.base_workspace import BaseWorkspaceCommand
from datenstrecke.learning.notebook import notebook_write


class Command(BaseWorkspaceCommand):
    help = "Print a query or sql transform as Polars code, or the training code of a model as a notebook."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("transform", help="A transform, or a model")
        super().add_arguments(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        transform = options["transform"]
        workspace = self.valid(options)
        found = workspace.project
        if found.kinds.get(transform) == "model":
            manifest = workspace.snapshot(transform)
            if manifest is None or manifest.model is None:
                raise CommandError(f"{transform} has no version in {options['env']}. Build it first")
            self.stdout.write(notebook_write(transform, manifest.model), ending="")
            return
        if transform not in found.transforms:
            raise CommandError(f"No transform or model {transform}")
        self.stdout.write(found.transforms[transform].export(transform, workspace.context), ending="")
