import asyncio
import threading
from typing import Any

import structlog
from django.core.management.base import BaseCommand, CommandParser

from datenstrecke.integrations.sandbox import sandbox_active
from datenstrecke.integrations.temporal import DEFAULT, INTERACTIVE
from datenstrecke.integrations.worker import worker_run
from datenstrecke.releases.services import release_schedule
from datenstrecke.runs.services.environments import environments_warm, environments_watch
from datenstrecke.runs.services.lateness import lateness_schedule
from datenstrecke.runs.services.remote_sync import remotes_schedule
from datenstrecke.runs.services.snapshots import retention_schedule

logger = structlog.get_logger(__name__)


class Command(BaseCommand):
    help = "Runs the nodes, previews and notebooks of one pool."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--pool", default=DEFAULT)

    def handle(self, *args: Any, **options: Any) -> None:
        pool = options["pool"]
        # A worker that should have a jail and can't make one stops here, and not at the first step of somebody.
        logger.info("sandbox checked", active=sandbox_active())
        if pool == INTERACTIVE:
            # The first preview of a new project should not wait for an install.
            threading.Thread(target=environments_warm, daemon=True).start()
            lateness_schedule()
            release_schedule()
            remotes_schedule()
        if pool == DEFAULT:
            retention_schedule()
        threading.Thread(target=environments_watch, daemon=True).start()
        logger.info("worker started", pool=pool)
        asyncio.run(worker_run(pool=pool))
