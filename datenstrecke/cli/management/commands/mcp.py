from typing import Any

from django.core.management.base import CommandError, CommandParser

from datenstrecke.cli.base import BaseCliCommand
from datenstrecke.cli.server import server_arguments, server_known


class Command(BaseCliCommand):
    help = "Serve the tools with which an AI agent works on a project of the server, on stdin and stdout."

    def add_arguments(self, parser: CommandParser) -> None:
        server_arguments(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        url, token = server_known(options)
        try:
            from datenstrecke.mcp.api import Api
            from datenstrecke.mcp.server import server_create
        except ModuleNotFoundError as error:
            raise CommandError(f"{error}. Install datenstrecke with the extra `mcp`") from error
        server_create(Api(url, token)).run()
