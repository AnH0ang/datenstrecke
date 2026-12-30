import sys
from importlib.metadata import version
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from datenstrecke.core.documents import DocumentError
from datenstrecke.core.exceptions import DefinitionError, StepError


class BaseCliCommand(BaseCommand):
    """A command for a person at a terminal: Django's own options are not shown, and what is wrong is one line."""

    requires_system_checks = []
    suppressed_base_arguments = {
        "--version", "--verbosity", "--settings", "--pythonpath", "--traceback", "--no-color", "--force-color",
    }  # fmt: skip

    def get_version(self) -> str:
        return version("datenstrecke")

    def execute(self, *args: Any, **options: Any) -> str | None:
        try:
            return super().execute(*args, **options)
        except (CommandError, DefinitionError, StepError, DocumentError, ValueError) as error:
            self.stderr.write(f"error  {error}")
            sys.exit(2)
