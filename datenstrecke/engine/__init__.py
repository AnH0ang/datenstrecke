"""The engine. It imports nothing from Django."""

from datenstrecke.engine import checks, connections, nodes, ops
from datenstrecke.engine.family import plugins_load

for group in ("nodes", "ops", "checks", "connections"):
    plugins_load(f"datenstrecke.{group}")

__all__ = ["checks", "connections", "nodes", "ops"]
