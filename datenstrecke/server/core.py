"""Puts the application together."""

from typing import Any

from advanced_alchemy.extensions.litestar import SQLAlchemyPlugin
from click import Group
from granian.utils.proxies import wrap_asgi_with_proxy_headers
from litestar import Router
from litestar.config.app import AppConfig
from litestar.config.csrf import CSRFConfig
from litestar.di import Provide
from litestar.exceptions import HTTPException
from litestar.middleware import DefineMiddleware
from litestar.middleware.csrf import CSRFMiddleware
from litestar.openapi import OpenAPIConfig
from litestar.openapi.spec import Components, SecurityScheme, Server
from litestar.plugins import CLIPlugin, InitPlugin
from litestar.stores.memory import MemoryStore
from litestar.types import Message, Scope
from litestar_granian import GranianPlugin

from datenstrecke.server import config
from datenstrecke.server.cli import commands_add
from datenstrecke.server.controllers import CONTROLLERS
from datenstrecke.server.db.session import Session
from datenstrecke.server.dependencies import principal_provide, project_provide
from datenstrecke.server.domain.access.audit import AuditMiddleware
from datenstrecke.server.domain.access.guards import signed_in
from datenstrecke.server.domain.accounts.authentication import (
    COOKIE,
    AuthenticationMiddleware,
    SessionCsrfMiddleware,
)
from datenstrecke.server.domain.accounts.controllers.providers import ProviderController
from datenstrecke.server.domain.web.plugin import StudioPlugin
from datenstrecke.server.lib.exceptions import (
    ApplicationError,
    application_error_answer,
    http_error_answer,
    unexpected_error_answer,
)
from datenstrecke.server.lib.hosts import HostMiddleware
from datenstrecke.server.lib.log import logging_setup
from datenstrecke.server.lib.openapi import DocumentController, operation_id
from datenstrecke.server.settings import ROOT, settings_get

LARGEST = 50 * 1024 * 1024
"""Bytes of a body. An upload has no limit, because it goes to the disk."""
SECURITY = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"same-origin"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"x-frame-options", b"SAMEORIGIN"),
]


async def security_headers(message: Message, scope: Scope) -> None:
    if message["type"] == "http.response.start":
        message["headers"] = [*message["headers"], *SECURITY]


class ApplicationCore(InitPlugin, CLIPlugin):
    """The API, the Studio and the commands."""

    def on_cli_init(self, cli: Group) -> None:
        commands_add(cli)

    def on_app_init(self, app_config: AppConfig) -> AppConfig:
        server = settings_get().server
        logging_setup(debug=server.debug)
        csrf = CSRFConfig(secret=server.secret_key, cookie_secure=server.secure_cookies)
        app_config.logging_config = None
        app_config.request_max_body_size = LARGEST
        app_config.plugins.extend(
            [
                SQLAlchemyPlugin(config=config.alchemy),
                GranianPlugin(static="auto"),
                StudioPlugin(folder=ROOT / "static" / "studio", live=server.debug, csrf=csrf),
            ]
        )
        app_config.stores = {"throttle": MemoryStore()}
        app_config.before_send.append(security_headers)
        # TLS ends at Caddy, or at portless in development. Caddy keeps these headers only from trusted proxies.
        app_config.middleware.append(proxy_headers)
        if server.hosts:
            app_config.middleware.append(HostMiddleware(server.hosts))
        app_config.dependencies |= {
            "principal": Provide(principal_provide),
            "current_project": Provide(project_provide),
        }
        app_config.signature_namespace |= {"Session": Session}
        handlers: dict[Any, Any] = {
            ApplicationError: application_error_answer,
            HTTPException: http_error_answer,
            Exception: unexpected_error_answer,
        }
        app_config.exception_handlers.update(handlers)
        app_config.route_handlers += [api_make(csrf), providers_make(csrf)]
        app_config.openapi_config = openapi_make()
        return app_config


def proxy_headers(app: Any) -> Any:
    """The scheme and the client that the proxy names. Nothing else reaches the server."""
    return wrap_asgi_with_proxy_headers(app, trusted_hosts="*")


def api_make(csrf: CSRFConfig) -> Router:
    return Router(
        path="/api/v1",
        route_handlers=[*CONTROLLERS, DocumentController],
        guards=[signed_in],
        middleware=[
            DefineMiddleware(SessionCsrfMiddleware, config=csrf),
            DefineMiddleware(AuthenticationMiddleware, exclude_from_auth_key="exclude_from_auth"),
            AuditMiddleware(),
        ],
        security=[{"token": []}, {"session": []}],
    )


def providers_make(csrf: CSRFConfig) -> Router:
    return Router(
        path="/",
        route_handlers=[ProviderController],
        middleware=[DefineMiddleware(CSRFMiddleware, config=csrf)],
        include_in_schema=False,
    )


def openapi_make() -> OpenAPIConfig:
    return OpenAPIConfig(
        title="datenstrecke",
        version="1",
        servers=[Server(url="/")],
        use_handler_docstrings=True,
        operation_id_creator=operation_id,
        components=Components(
            security_schemes={
                "session": SecurityScheme(type="apiKey", security_scheme_in="cookie", name=COOKIE),
                "token": SecurityScheme(type="http", scheme="bearer"),
            }
        ),
        render_plugins=[],
    )
