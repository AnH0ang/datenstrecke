from typing import Any

from django.core.management.base import CommandParser

from datenstrecke.cli.base_workspace import BaseWorkspaceCommand
from datenstrecke.runs.plan import plan_create


class Command(BaseWorkspaceCommand):
    help = "Show what a build would do, and why."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("targets", nargs="*", help="Datasets, transforms or flows. None means everything.")
        parser.add_argument("--force", action="store_true", help="Run the targets even if they are current")
        super().add_arguments(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        for step in plan_create(self.valid(options), options["targets"], force=options["force"]).steps:
            self.stdout.write(f"  {step.action:<6} {step.node:<18} {step.fingerprint}  {step.reason}")
