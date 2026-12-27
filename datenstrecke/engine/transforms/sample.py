from typing import Literal

from datenstrecke.engine.ops.sample import Sampling
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class SampleTransform(Sampling, BaseSingleTransform):
    """Keeps some rows, chosen at random. Every build chooses the same ones."""

    type: Literal["sample"] = "sample"
