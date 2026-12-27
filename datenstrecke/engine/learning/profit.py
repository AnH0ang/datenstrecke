"""What right and wrong predictions are worth."""

from typing import Self

from pydantic import Field, model_validator

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.learning.answers import Answers


class Profit(BaseSpec):
    """What one row of each kind brings in. A cost is a negative number. Positive is the second of two classes."""

    true_positive: float = Field(default=0, description="Found, such as a customer who is called and stays")
    false_positive: float = Field(default=0, description="A false alarm, such as a call that was not needed")
    false_negative: float = Field(default=0, description="Missed, such as a customer who leaves without a call")
    true_negative: float = Field(default=0, description="Rightly left alone")

    @model_validator(mode="after")
    def one_value(self) -> Self:
        if not any(self.model_dump().values()):
            raise ValueError("Give at least one value that is not 0")
        return self

    def average(self, answers: Answers) -> float:
        """The profit per row."""
        said = answers.predicted == answers.model.classes[1]
        found = {
            "true_positive": said & answers.positive,
            "false_positive": said & ~answers.positive,
            "false_negative": ~said & answers.positive,
            "true_negative": ~said & ~answers.positive,
        }
        return float(sum(rows.mean() * getattr(self, name) for name, rows in found.items()))
