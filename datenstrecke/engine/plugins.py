"""The packages that add transform types, ops, checks and connection types, through their entry points."""

import logging
from importlib.metadata import EntryPoint, entry_points
from typing import Any

from datenstrecke.engine.checks import BaseCheck
from datenstrecke.engine.connections import BaseConnection
from datenstrecke.engine.ops import BaseOp
from datenstrecke.engine.transforms import BaseTransform

FAMILIES: dict[str, Any] = {
    "transforms": BaseTransform,
    "ops": BaseOp,
    "checks": BaseCheck,
    "connections": BaseConnection,
}
BROKEN: list[str] = []
"""What could not be loaded: which package, and why."""


def plugins_load() -> None:
    """Load what every installed package adds. One that is broken is left out, and stops none of the others."""
    plugins = [plugin for family in FAMILIES for plugin in entry_points(group=f"datenstrecke.{family}")]
    for plugin in plugins:
        plugin_load(plugin)
    if plugins:
        from datenstrecke.engine.dataset import Dataset
        from datenstrecke.engine.flow import Flow

        # A dataset lists its checks and a query its ops. Both were built before the packages added theirs.
        for model in (Dataset, *BaseTransform.registry.values(), Flow):
            model.model_rebuild(force=True)


def plugin_load(plugin: EntryPoint) -> None:
    before = {name: dict(family.registry) for name, family in FAMILIES.items()}
    try:
        plugin.load()
        for name, family in FAMILIES.items():
            for member in set(family.registry.values()) - set(before[name].values()):
                # A field can name a type that does not exist. Without this, it would show up in every flow.
                member.model_rebuild()
    except Exception as error:
        for name, family in FAMILIES.items():
            family.registry.clear()
            family.registry.update(before[name])
        package = f"{plugin.dist.name} {plugin.dist.version}" if plugin.dist else plugin.name
        reason = f"{type(error).__name__}: {error}".split("\n")[0]
        BROKEN.append(f"The package {package} is broken, so {plugin.value} was left out. {reason}")
        logging.getLogger("datenstrecke").warning(BROKEN[-1])


def broken_shown() -> str:
    """For the end of a message about something unknown, which a broken package may have brought."""
    return "".join(f". {text}" for text in BROKEN)
