from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.model import Model


@dataclass(frozen=True)
class Subject:
    """What a warning looks at: a model, and the rows that measured it."""

    answers: Answers
    rows: pl.DataFrame
    """The rows that give the metrics, without what the model says."""
    metric: str
    """The main metric."""
    metrics: dict[str, float]
    before: dict[str, float] = field(default_factory=dict)
    """The same metrics on the rows that the model learned from, or in an evaluation, those of the validation."""
    learned: pl.DataFrame | None = None
    """Every row that the model learned from. An evaluation has only the sample of the model."""
    weights: dict[str, float] = field(default_factory=dict)
    """How much the model depends on each feature, as a share."""

    @property
    def model(self) -> Model:
        return self.answers.model


class Finding(BaseModel):
    code: str
    message: str


class BaseWarning(ABC):
    code: ClassVar[str]

    @abstractmethod
    def find(self, subject: Subject) -> str | None:
        """What is wrong and what to do about it, in one or two sentences."""


def warnings_find(subject: Subject) -> list[Finding]:
    checked = [(kind.code, kind().find(subject)) for kind in BaseWarning.__subclasses__()]
    return [Finding(code=code, message=message) for code, message in checked if message]
