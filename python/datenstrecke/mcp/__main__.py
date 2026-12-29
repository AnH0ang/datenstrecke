"""Serves the tools on stdin and stdout. `datenstrecke mcp` starts it."""

import os
from importlib.metadata import version

from datenstrecke.mcp.api import Api
from datenstrecke.mcp.server import server_create

if __name__ == "__main__":
    api = Api(os.environ["DATENSTRECKE_URL"], os.environ["DATENSTRECKE_TOKEN"])
    server_create(api, version("datenstrecke")).run()
