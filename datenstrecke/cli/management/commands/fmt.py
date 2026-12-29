import sys
from typing import Any

from django.core.management.base import CommandParser

from datenstrecke.cli.base_project import BaseProjectCommand
from datenstrecke.core.formatting import document_format
from datenstrecke.flows.flow import MANIFEST
from datenstrecke.projects.local import root_find


class Command(BaseProjectCommand):
    help = "Rewrite YAML files in the canonical style."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--check", dest="only_check", action="store_true", help="Change nothing, fail if a file would change"
        )
        super().add_arguments(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        root, only_check = root_find(options["project"]), options["only_check"]
        files = [*sorted((root / "flows").glob("*.y*ml")), *sorted((root / "reports").glob("*.y*ml"))]
        changed = 0
        for path in [root / MANIFEST, *files]:
            text = path.read_text()
            formatted = document_format(text)
            if formatted != text:
                changed += 1
                self.stdout.write(f"  {'would change' if only_check else 'formatted'} {path.relative_to(root)}")
                if not only_check:
                    path.write_text(formatted)
        if only_check and changed:
            sys.exit(1)
