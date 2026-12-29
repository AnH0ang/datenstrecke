"""The trees inside a model, in one shape for every library. Each library is one file."""

from datenstrecke.learning.trees.reading import tree_read, trees_count
from datenstrecke.learning.trees.tree import Branch, Tree
from datenstrecke.spec import members_load

__all__ = ["Branch", "Tree", "tree_read", "trees_count"]

members_load(__name__, __path__)
