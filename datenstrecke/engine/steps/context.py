"""What a step may ask for besides its inputs."""

import logging
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from datenstrecke.engine.expressions import Context


@dataclass(frozen=True)
class RunContext:
    """What a step gets when it asks for `ctx: Context`."""

    run_date: date
    environment: str
    params: dict[str, Any]
    logger: logging.Logger
    scratch: Path = field(default_factory=lambda: Path(tempfile.mkdtemp(prefix="datenstrecke-")))

    @classmethod
    def of(cls, context: Context) -> "RunContext":
        return cls(context.run_date, context.environment, context.params, logging.getLogger("datenstrecke.step"))
