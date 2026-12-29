"""Starting points for a project, one per file. The example projects of the repository are three of them."""

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.projects.templates.bakery import Bakery
from datenstrecke.projects.templates.base import BaseTemplate
from datenstrecke.projects.templates.bikeshare import Bikeshare
from datenstrecke.projects.templates.churn import Churn
from datenstrecke.projects.templates.empty import Empty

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
