"""Finds the program `datenstrecke`, which is written in Rust and comes with the package."""

import shutil
import sys
from pathlib import Path

from datenstrecke.errors import StepError

NAME = "datenstrecke"


def program_find() -> str:
    """The one beside this Python goes first. An editor often runs an environment without having it activated."""
    program = shutil.which(NAME, path=str(Path(sys.executable).parent)) or shutil.which(NAME)
    if program is None:
        raise StepError(f"The program {NAME} was not found. It comes with the package datenstrecke")
    return program
