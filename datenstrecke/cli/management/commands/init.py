import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from django.core.management.base import CommandError, CommandParser

from datenstrecke.cli.base import BaseCliCommand
from datenstrecke.projects.templates import template_get


class Command(BaseCliCommand):
    help = "Create a project skeleton."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("name", help="Folder and project name")
        parser.add_argument("--template", default="empty", help="empty, churn, bakery or bikeshare")

    def handle(self, *args: Any, **options: Any) -> None:
        folder = Path(options["name"])
        if folder.exists() and any(folder.iterdir()):
            raise CommandError(f"{folder} is not empty")
        chosen = template_get(options["template"])
        for path, text in chosen.files(folder.name).items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_text(text)
        # The connection `project` is the folder `data` itself on a laptop.
        chosen.seed(folder / "data", folder / "data")
        # Only uv can finish the lockfile: it holds the hashes that PyPI has of the installed version.
        uv = shutil.which(os.environ.get("UV", "uv"))
        if uv is None or subprocess.run([uv, "lock", "--quiet"], cwd=folder, check=False).returncode:
            self.stderr.write(f"warn   {folder / 'uv.lock'} is not up to date. Run uv lock in the project")
        self.stdout.write(f"Created {folder}. Next: cd {folder} && uv run datenstrecke build")
