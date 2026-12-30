"""Starts the command line. Exit code 0 is success, 1 a failed step, check or test, 2 an invalid project."""

import os
import sys
from importlib.metadata import version

from django.core.management import ManagementUtility, get_commands, load_command_class
from django.core.management.base import BaseCommand

from datenstrecke.core.messages import suggest

APP = "datenstrecke.cli"


class CommandLine(ManagementUtility):
    """Django runs the commands. Its own are for a server, so only the ones of this app are offered."""

    def commands(self) -> list[str]:
        return sorted(name for name, app in get_commands().items() if app == APP)

    def execute(self) -> None:
        if self.argv[1:] in (["--version"], ["version"]):
            sys.stdout.write(f"{version('datenstrecke')}\n")
            return
        super().execute()

    def main_help_text(self, commands_only: bool = False) -> str:
        if commands_only:
            return "\n".join(self.commands())
        return "\n".join(
            [
                "Build Polars pipelines and models from files.",
                "",
                f"Usage: {self.prog_name} COMMAND [ARGUMENTS] [OPTIONS]",
                "",
                *(f"  {name:<8} {load_command_class(APP, name).help}" for name in self.commands()),
                "",
                f"{self.prog_name} help COMMAND says what a command takes.",
            ]
        )

    def fetch_command(self, subcommand: str) -> BaseCommand:
        if subcommand not in self.commands():
            sys.stderr.write(f"error  No command {subcommand}{suggest(subcommand, self.commands())}\n")
            sys.exit(2)
        return load_command_class(APP, subcommand)


def main() -> None:
    # The environment may name the settings of a server. The command line never runs with them.
    os.environ["DJANGO_SETTINGS_MODULE"] = f"{APP}.settings"
    CommandLine(["datenstrecke", *sys.argv[1:]]).execute()
