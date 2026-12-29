"""The start of the command line, in a process of its own, as a person runs it."""

import subprocess
import sys
from importlib.metadata import version

RUN = "from datenstrecke.cli.main import main; main()"


def call(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-c", RUN, *arguments], capture_output=True, text=True, check=False)


def test_it_offers_its_own_commands_and_none_of_django() -> None:
    # The tests run with the settings of the server in the environment. The command line takes its own.
    done = call()
    assert done.returncode == 0
    assert "  check    Validate files, references, expressions and derived schemas" in done.stdout
    assert "runserver" not in done.stdout
    refused = call("runserver")
    assert (refused.returncode, refused.stderr) == (2, "error  No command runserver\n")


def test_a_misspelled_command_names_the_closest_one() -> None:
    done = call("chek")
    assert (done.returncode, done.stderr) == (2, "error  No command chek. Did you mean check?\n")


def test_the_help_of_a_command_shows_its_options_and_none_of_django() -> None:
    told = call("plan", "--help").stdout
    assert "--param NAME=VALUE" in told
    assert "--project, -C FOLDER" in told
    assert "--settings" not in told
    assert "--traceback" not in told


def test_the_version_is_the_one_of_datenstrecke() -> None:
    assert call("--version").stdout == f"{version('datenstrecke')}\n"
    assert call("plan", "--version").stdout == f"{version('datenstrecke')}\n"
