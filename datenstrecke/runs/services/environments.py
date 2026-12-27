import uuid

import structlog
from django.conf import settings

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.templates import TEMPLATES
from datenstrecke.integrations.runtime import environment_ensure

logger = structlog.get_logger(__name__)


def environments_warm() -> None:
    """Install the environments of the templates, so that a new project starts at once."""
    # An empty project has the environment of the example that it shares its lockfile with.
    for template in {template.example: template for template in TEMPLATES.values()}.values():
        folder = settings.ENVIRONMENTS_DIR / "templates" / uuid.uuid4().hex[:8]
        folder.mkdir(parents=True, exist_ok=True)
        files = template.files(template.example, source=str(settings.PACKAGE_DIR))
        for name in ("pyproject.toml", "uv.lock"):
            (folder / name).write_text(files[name])
        try:
            environment_ensure(folder)
            logger.info("template environment is ready", template=template.example)
        except ApplicationError as error:
            logger.warning("template environment was not installed", template=template.example, error=str(error))
