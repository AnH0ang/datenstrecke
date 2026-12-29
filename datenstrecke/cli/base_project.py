from pathlib import Path

from django.core.management.base import CommandParser

from datenstrecke.cli.base import BaseCliCommand


class BaseProjectCommand(BaseCliCommand):
    """A command that works on a project folder."""

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--project", "-C", type=Path, default=Path(), metavar="FOLDER", help="The project folder")
