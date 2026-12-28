"""Serves the Studio: its page, and in a release also its files."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from litestar import Response, get
from litestar.config.app import AppConfig
from litestar.config.csrf import CSRFConfig
from litestar.datastructures import CacheControlHeader
from litestar.exceptions import NotFoundException
from litestar.middleware import DefineMiddleware
from litestar.middleware.csrf import CSRFMiddleware
from litestar.plugins import InitPlugin
from litestar.static_files import create_static_files_router

from datenstrecke.server.domain.web.vite import BASE, page_make

ELSEWHERE = ("api", "accounts", "static", "admin", "mlflow", "temporal", "notebooks")
"""What is missing below these paths is an error and not the page, so that a tab from before an update notices that its
files are gone."""


@dataclass(frozen=True)
class Mount:
    """A folder that the web server can serve by itself."""

    route: str
    directory: Path
    directory_index: str | None = None


@dataclass(frozen=True)
class Mounts:
    mounts: list[Mount]
    placement: str = "native"


class StudioPlugin(InitPlugin):
    def __init__(self, *, folder: Path, live: bool, csrf: CSRFConfig) -> None:
        self.folder, self.live, self.csrf = folder, live, csrf

    def get_static_server_config(self) -> Mounts:
        """Granian asks for this, and then serves the files without Python."""
        return Mounts([Mount(f"{BASE}assets", self.folder / "assets")])

    def on_app_init(self, app_config: AppConfig) -> AppConfig:
        built = self.live or (self.folder / "manifest.json").exists()
        page = page_make(self.folder, live=self.live) if built else b"The Studio is not built"

        # The page brings the cookie with the token that the first POST needs.
        @get(
            ["/", "/{path:path}"],
            include_in_schema=False,
            middleware=[DefineMiddleware(CSRFMiddleware, config=self.csrf)],
            opt={"exclude_from_auth": True},
        )
        async def studio(path: str = "") -> Response[bytes]:
            if path.strip("/").partition("/")[0] in ELSEWHERE:
                raise NotFoundException
            return Response(page, media_type="text/html", headers=NEVER_KEPT)

        app_config.route_handlers.append(studio)
        if not self.live and self.folder.exists():
            app_config.route_handlers.append(
                create_static_files_router(
                    path=BASE.rstrip("/"),
                    directories=[self.folder],
                    include_in_schema=False,
                    opt={"exclude_from_auth": True},
                    cache_control=CacheControlHeader(max_age=3600, public=True),
                )
            )
        return app_config


NEVER_KEPT: dict[str, Any] = {"Cache-Control": "max-age=0, no-cache, no-store, must-revalidate, private"}
