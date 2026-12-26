import hashlib
from collections.abc import Mapping
from typing import Annotated, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.data import Name
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.steps import StepDescription
from datenstrecke.engine.transforms.base import DATA, LazyTransform, Signature

PLACE = "__place"


class Split(LazyTransform):
    """Divides rows into named parts. Every part is an output port."""

    type: Literal["split"] = "split"
    into: Annotated[dict[Name, float], Field(min_length=2, description="Part, which is an output port, to fraction")]
    by: list[str] = Field(default=[], description="Rows with the same key land in the same part on every build")
    seed: int = Field(default=0, description="Changes the assignment")

    def signature(self, steps: Mapping[str, StepDescription]) -> Signature:
        return Signature(dict(self.takes), dict.fromkeys(self.into, "dataset"))

    def problems(self) -> list[tuple[str, str]]:
        total = sum(self.into.values())
        return [] if abs(total - 1) < 1e-9 else [("into", f"The fractions sum to {total:g}, not to 1")]

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frame = inputs[DATA]
        keys = self.by
        if not keys:
            frame, keys = frame.with_row_index("__row"), ["__row"]
        # The keys are named here, so that a missing column fails before the hash runs.
        placed = frame.with_columns(
            pl.struct(pl.col(key).cast(pl.String) for key in keys)
            .map_batches(self.places, return_dtype=pl.Float64)
            .alias(PLACE)
        )
        parts, start = {}, 0.0
        for index, (name, fraction) in enumerate(self.into.items()):
            end = 1.0 if index == len(self.into) - 1 else start + fraction
            inside = (pl.col(PLACE) >= start) & (pl.col(PLACE) < end)
            parts[name] = placed.filter(inside).drop([PLACE, "__row"], strict=False)
            start = end
        return parts

    def places(self, keys: pl.Series) -> pl.Series:
        """A number in [0, 1) per row. Polars promises no stable hash between versions, so this one is fixed."""
        salt = f"{self.seed}|".encode()
        seen: dict[tuple, float] = {}
        for row in keys.struct.unnest().unique().iter_rows():
            text = "\x1f".join("\x00" if value is None else value for value in row)
            digest = hashlib.blake2b(salt + text.encode(), digest_size=8).digest()
            seen[row] = int.from_bytes(digest, "big") / 2**64
        return pl.Series([seen[row] for row in keys.struct.unnest().iter_rows()], dtype=pl.Float64)
