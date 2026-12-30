"""Runs a command of the command line inside a test, without the process that `datenstrecke` starts."""

import io
from dataclasses import dataclass

from django.core.management import call_command, load_command_class


@dataclass(frozen=True)
class Done:
    exit_code: int
    output: str
    """What the command printed, with its errors among the rest."""


def command_run(name: str, *arguments: str) -> Done:
    printed = io.StringIO()
    try:
        call_command(load_command_class("datenstrecke.cli", name), *arguments, stdout=printed, stderr=printed)
    except SystemExit as stop:
        return Done(int(stop.code or 0), printed.getvalue())
    return Done(0, printed.getvalue())
