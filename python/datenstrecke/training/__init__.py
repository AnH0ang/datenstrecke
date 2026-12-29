"""The transforms that train and measure models."""

from datenstrecke.spec import members_load
from datenstrecke.training.base_train import BaseTrain
from datenstrecke.training.evaluate import Evaluate

__all__ = ["BaseTrain", "Evaluate"]

members_load(__name__, __path__)
