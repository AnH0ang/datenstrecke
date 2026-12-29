from typing import Any

from django.core.management.base import CommandError

from datenstrecke.cli.base_project import BaseProjectCommand
from datenstrecke.flows.flow import MANIFEST
from datenstrecke.projects.local import LocalProject, root_find


class Command(BaseProjectCommand):
    help = "Upgrade files to the current format version."

    def handle(self, *args: Any, **options: Any) -> None:
        found = LocalProject(root_find(options["project"])).load()
        if not found.manifest:
            wrong = [item.message for item in found.diagnostics if item.file == MANIFEST]
            raise CommandError(wrong[0] if wrong else f"{MANIFEST} is not valid")
        self.stdout.write(f"Format version {found.manifest.version} is current. Nothing to migrate")
