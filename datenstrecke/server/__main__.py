"""`datenstrecke-server`: the commands of Litestar, with those of the server."""

import os
import sys


def run_cli() -> None:
    os.environ.setdefault("LITESTAR_APP", "datenstrecke.server.asgi:create_app")
    try:
        from litestar.cli.main import litestar_group
    except ImportError as error:
        sys.exit(f"The server needs more libraries: pip install 'datenstrecke[server]' ({error})")
    litestar_group()


if __name__ == "__main__":
    run_cli()
