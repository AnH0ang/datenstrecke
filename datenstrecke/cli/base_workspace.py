import sys
from datetime import date
from typing import Any

from django.core.management.base import CommandParser

from datenstrecke.cli.base_project import BaseProjectCommand
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.projects.local import LocalProject, root_find
from datenstrecke.runs.workspace import Workspace


def params_parse(given: list[str]) -> dict[str, str]:
    values = {}
    for item in given:
        name, separator, value = item.partition("=")
        if not separator:
            raise DefinitionError(f"--param takes name=value, not {item}")
        values[name] = value
    return values


class BaseWorkspaceCommand(BaseProjectCommand):
    """A command that reads the project in an environment, on a date and with values for its parameters."""

    def add_arguments(self, parser: CommandParser) -> None:
        super().add_arguments(parser)
        parser.add_argument("--env", default="dev", help="prod, or the name of a branch")
        parser.add_argument("--param", action="append", default=[], metavar="NAME=VALUE", help="May be repeated")
        parser.add_argument("--date", dest="day", metavar="DATE", help="Logical date of the run, as 2026-12-26")

    def opened(self, options: dict[str, Any]) -> Workspace:
        run_date = date.fromisoformat(options["day"]) if options["day"] else None
        local = LocalProject(root_find(options["project"]), options["env"])
        return local.workspace(run_date, params_parse(options["param"]))

    def valid(self, options: dict[str, Any]) -> Workspace:
        """A project whose files are right. Prints what is wrong and stops otherwise."""
        workspace = self.opened(options)
        for item in workspace.project.errors:
            self.stderr.write(item.shown())
        if workspace.project.errors:
            sys.exit(2)
        return workspace
