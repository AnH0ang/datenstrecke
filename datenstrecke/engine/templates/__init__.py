"""Starting points for a project, one per file. The example projects of the repository are three of them."""

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.templates.bakery import Bakery
from datenstrecke.engine.templates.base import BaseTemplate
from datenstrecke.engine.templates.bikeshare import Bikeshare
from datenstrecke.engine.templates.churn import Churn
from datenstrecke.engine.templates.empty import Empty

__all__ = ["TEMPLATES", "BaseTemplate", "template_get"]

TEMPLATES: dict[str, BaseTemplate] = {
    "empty": Empty(),
    "churn": Churn(),
    "bakery": Bakery(),
    "bikeshare": Bikeshare(),
}


def template_get(name: str) -> BaseTemplate:
    if name not in TEMPLATES:
        raise DefinitionError(f"No template {name}. Use one of: {', '.join(TEMPLATES)}")
    return TEMPLATES[name]
