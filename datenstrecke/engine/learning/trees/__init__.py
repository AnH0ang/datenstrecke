"""The trees inside a model, in one shape for every library. Each library is one file."""

from datenstrecke.engine.family import members_load
from datenstrecke.engine.learning.trees.reading import tree_read, trees_count
from datenstrecke.engine.learning.trees.tree import Branch, Tree

__all__ = ["Branch", "Tree", "tree_read", "trees_count"]

members_load(__name__, __path__)
