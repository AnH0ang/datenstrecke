"""What an operator runs on the server."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import click
import structlog

from datenstrecke.server.settings import settings_get

logger = structlog.get_logger(__name__)


def commands_add(cli: click.Group) -> None:
    for command in (setup, worker, users, document):
        cli.add_command(command)


def in_session(work: Callable[[Any], Awaitable[None]]) -> None:
    """Do something with a session of its own, and commit it."""
    from datenstrecke.server import config
    from datenstrecke.server.lib.exceptions import ApplicationError

    async def run() -> None:
        async with config.alchemy.open() as session:
            await work(session)
            await session.commit()
        await config.alchemy.engine.dispose()

    try:
        asyncio.run(run())
    except ApplicationError as error:
        raise click.ClickException(error.message) from error


@click.command()
def setup() -> None:
    """Write the preset roles and pools, and the first administrator if one is configured."""
    from datenstrecke.server.domain.access.services.roles import RoleService
    from datenstrecke.server.domain.accounts.services.setup import administrator_setup
    from datenstrecke.server.domain.runs.services.pools import PoolService

    server = settings_get().server

    async def work(session: Any) -> None:
        await RoleService(session).setup()
        await PoolService(session).setup()
        if server.admin_email and server.admin_password and server.password_sign_in:
            await administrator_setup(session, email=server.admin_email, password=server.admin_password)

    in_session(work)
    click.echo("Roles and pools are ready")


@click.command()
@click.option("--pool", default="default", show_default=True, help="The pool whose work it does.")
def worker(pool: str) -> None:
    """Run the steps, previews and notebooks of one pool."""
    import uvloop

    from datenstrecke.server.worker import pool_serve

    uvloop.run(pool_serve(pool))


@click.group()
def users() -> None:
    """Accounts, for what the Studio has no page for."""


@users.command("create-admin")
@click.option("--email", prompt=True)
@click.password_option()
def create_admin(email: str, password: str) -> None:
    """Create an administrator of the instance, or give an account this role and a new password."""
    from datenstrecke.server.domain.accounts.services.setup import administrator_setup

    async def work(session: Any) -> None:
        await administrator_setup(session, email=email, password=password)

    in_session(work)
    click.echo(f"{email} is an administrator")


@users.command()
@click.argument("email")
def deactivate(email: str) -> None:
    """Switch an account off. Nobody can sign in to it, and its sessions and tokens stop working at once."""
    account_switch(email, active=False)
    click.echo(f"{email} is switched off")


@users.command()
@click.argument("email")
def activate(email: str) -> None:
    """Switch an account on again, with the roles that it had."""
    account_switch(email, active=True)
    click.echo(f"{email} is switched on")


def account_switch(email: str, *, active: bool) -> None:
    from datenstrecke.server.domain.accounts.services.users import UserService
    from datenstrecke.server.lib.exceptions import ApplicationError

    async def work(session: Any) -> None:
        accounts = UserService(session)
        user = await accounts.get_one_or_none(username=email.lower())
        if user is None:
            raise ApplicationError(f"There is no account for {email}")
        await accounts.activate(user, active)

    in_session(work)


@click.command("openapi")
@click.argument("file", type=click.Path(path_type=Path))
def document(file: Path) -> None:
    """Write the OpenAPI document to a file."""
    from datenstrecke.server.asgi import create_app
    from datenstrecke.server.lib.openapi import document_write

    file.write_text(document_write(create_app()))
