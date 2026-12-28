from abc import ABC, abstractmethod
from typing import Any, Self

from pydantic import Field, model_validator

from datenstrecke.engine.explorations import BaseExploration
from datenstrecke.engine.explorations.condition import Condition
from datenstrecke.engine.reports.items.base import BaseItem


class BaseDataItem(BaseItem, ABC):
    """An item that shows a dataset, or the result of a query over the datasets."""

    dataset: str = Field(default="", description="The dataset that it shows")
    query: str = Field(default="", description="One SELECT over the datasets, in the place of a dataset")
    filters: list[Condition] = Field(default=[], description="Keeps the rows that fit all of them")

    @model_validator(mode="after")
    def one_source(self) -> Self:
        if bool(self.dataset) == bool(self.query):
            raise ValueError("Give either dataset or query")
        return self

    @property
    def source(self) -> dict[str, Any]:
        """What an exploration has to know about it."""
        return {"node": self.dataset, "query": self.query, "filters": self.filters}

    @abstractmethod
    def exploration(self) -> BaseExploration: ...
