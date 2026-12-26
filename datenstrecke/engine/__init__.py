"""The engine. It imports nothing from Django."""

from datenstrecke.engine import checks, connections, ops, transforms
from datenstrecke.engine.family import plugins_load

for group in ("transforms", "ops", "checks", "connections"):
    plugins_load(f"datenstrecke.{group}")

__all__ = ["checks", "connections", "ops", "transforms"]
