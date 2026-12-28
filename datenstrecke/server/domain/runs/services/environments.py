import uuid

import structlog

from datenstrecke.engine.templates import TEMPLATES
from datenstrecke.server.integrations.runtime import environment_ensure
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.settings import ROOT, settings_get

logger = structlog.get_logger(__name__)


async def environments_warm() -> None:
    """Install the environments of the templates, so that the first preview of a new project does not wait for one."""
    # An empty project has the environment of the example that it shares its lockfile with.
    for template in {template.example: template for template in TEMPLATES.values()}.values():
        folder = settings_get().server.environments / "templates" / uuid.uuid4().hex[:8]
        folder.mkdir(parents=True, exist_ok=True)
        files = template.files(template.example, source=str(ROOT))
        for name in ("pyproject.toml", "uv.lock"):
            (folder / name).write_text(files[name])
        try:
            await environment_ensure(folder)
            logger.info("template environment is ready", template=template.example)
        except ApplicationError as error:
            logger.warning("template environment was not installed", template=template.example, error=str(error))
