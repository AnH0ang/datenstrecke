from typing import Any

from django.core.management.base import CommandParser

from datenstrecke.cli.base_project import BaseProjectCommand
from datenstrecke.cli.server import project_key, remote, server_arguments, server_known
from datenstrecke.flows.loading import files_read
from datenstrecke.projects.local import root_find


class Command(BaseProjectCommand):
    help = "Commit the files of this folder to a branch on the server."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("branch", help="The branch on the server")
        parser.add_argument("--message", "-m", default="Push from the command line")
        server_arguments(parser)
        super().add_arguments(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        url, token = server_known(options)
        branch, key = options["branch"], project_key(options["project"])
        listed = remote(url, token, f"projects/{key}/files?ref={branch}")["files"]
        hashes = {item["path"]: item["hash"] for item in listed}
        files = [
            {"path": path, "content": text, "base_hash": hashes.get(path)}
            for path, text in files_read(root_find(options["project"])).items()
        ]
        body = {"branch": branch, "message": options["message"], "files": files}
        answer = remote(url, token, f"projects/{key}/commits", body)
        self.stdout.write(f"Committed {answer['commit'][:7]} to {branch}" if answer["changed"] else "Nothing to push")
