"""The engine. It imports nothing from Django."""

from importlib.metadata import entry_points

from datenstrecke.engine import checks, connections, ops, transforms

for family in ("transforms", "ops", "checks", "connections"):
    for plugin in entry_points(group=f"datenstrecke.{family}"):
        plugin.load()

__all__ = ["checks", "connections", "ops", "transforms"]
