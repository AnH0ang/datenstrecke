from typing import Self

from pydantic import Field, model_validator

from datenstrecke.core.family import BaseSpec

COLUMNS = 12
"""How many columns the grid of a page has."""


class Place(BaseSpec):
    """Where an item stands on the grid of a page, and how large it is there."""

    x: int = Field(ge=0, lt=COLUMNS, description="The column in which it starts, from 0 to 11")
    y: int = Field(ge=0, le=10_000, description="The row in which it starts, from 0. A row is 40 pixels high")
    width: int = Field(ge=1, le=COLUMNS, description="How many of the 12 columns it takes")
    height: int = Field(ge=1, le=100, description="How many rows it takes")

    @model_validator(mode="after")
    def on_the_page(self) -> Self:
        if self.x + self.width > COLUMNS:
            raise ValueError(f"It ends in column {self.x + self.width}, and the page has {COLUMNS}")
        return self
