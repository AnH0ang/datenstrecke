"""The engine. It imports nothing from Django."""

from importlib.metadata import entry_points

from datenstrecke.engine import checks, connections, ops, transforms

plugins = [
    plugin
    for family in ("transforms", "ops", "checks", "connections")
    for plugin in entry_points(group=f"datenstrecke.{family}")
]
for plugin in plugins:
    plugin.load()
if plugins:
    from datenstrecke.engine.dataset import Dataset
    from datenstrecke.engine.flow import Flow

    # A dataset lists its checks and a query its ops. Both were built before the packages added theirs.
    for model in (Dataset, *transforms.BaseTransform.registry.values(), Flow):
        model.model_rebuild(force=True)

__all__ = ["checks", "connections", "ops", "transforms"]
