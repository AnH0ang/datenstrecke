from pydantic import BaseModel


class Branch(BaseModel):
    """One node of a tree. The first one is the root."""

    parent: int | None
    """The place of the node above in the list."""
    rule: str
    """What is true for the rows that come here from the node above."""
    rows: int | None
    """How many rows came by while it learned, where the library keeps that."""
    value: float | None
    label: str = ""
    """The class that the value belongs to, when there are more than two."""
    leaf: bool
    """False for a node without branches says that the tree goes on below it."""


class Tree(BaseModel):
    nodes: list[Branch]
    number: int = 0
    total: int = 1
    """How many trees the model has."""
    unit: str
    """What the values are: a `share` of the rows, a predicted `value`, or a `score` that the trees add up."""
