import asyncio
import threading
from typing import Any, override

import structlog
from django.core.management.base import BaseCommand, CommandParser

from datenstrecke.integrations.temporal import DEFAULT, INTERACTIVE, worker_run
from datenstrecke.runs.services.environments import environments_warm
from datenstrecke.runs.services.snapshots import retention_schedule

logger = structlog.get_logger(__name__)


class Command(BaseCommand):
    help = "Runs the nodes, previews and notebooks of one pool."

    @override
    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--pool", default=DEFAULT)

    @override
    def handle(self, *args: Any, **options: Any) -> None:
        pool = options["pool"]
        if pool == INTERACTIVE:
            # The first preview of a new project should not wait for an install.
            threading.Thread(target=environments_warm, daemon=True).start()
        if pool == DEFAULT:
            retention_schedule()
        logger.info("worker started", pool=pool)
        asyncio.run(worker_run(pool=pool))
