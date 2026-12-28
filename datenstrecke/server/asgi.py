from litestar import Litestar


def create_app() -> Litestar:
    """The application, for Granian and for the commands."""
    from datenstrecke.server.core import ApplicationCore

    return Litestar(plugins=[ApplicationCore()])
