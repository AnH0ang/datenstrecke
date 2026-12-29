"""The ops of a query transform, one per file. An op is one class. The field that only it has is its key in YAML."""

from datenstrecke.core.family import members_load
from datenstrecke.ops.base import BaseOp

__all__ = ["BaseOp"]

members_load(__name__, __path__)
