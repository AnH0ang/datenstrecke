from typing import Literal

from datenstrecke.ops.sample import Sampling
from datenstrecke.transforms.base_single import BaseSingleTransform


class SampleTransform(Sampling, BaseSingleTransform):
    """Keeps some rows, chosen at random. Every build chooses the same ones."""

    type: Literal["sample"] = "sample"
