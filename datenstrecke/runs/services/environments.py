import uuid

import structlog
from django.conf import settings

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.templates import template_files
from datenstrecke.integrations.runtime import environment_ensure

logger = structlog.get_logger(__name__)


def environments_warm() -> None:
    """Install the environment of the templates, so that a new project starts at once."""
    folder = settings.ENVIRONMENTS_DIR / "templates" / uuid.uuid4().hex[:8]
    folder.mkdir(parents=True, exist_ok=True)
    files = template_files("empty", "churn", source=str(settings.PACKAGE_DIR))
    for name in ("pyproject.toml", "uv.lock"):
        (folder / name).write_text(files[name])
    try:
        environment_ensure(folder)
        logger.info("template environment is ready")
    except ApplicationError as error:
        logger.warning("template environment was not installed", error=str(error))
