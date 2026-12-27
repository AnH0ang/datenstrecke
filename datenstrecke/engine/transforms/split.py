import hashlib
from collections.abc import Mapping
from typing import Annotated, ClassVar, Literal, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import unset
from datenstrecke.engine.names import Name
from datenstrecke.engine.steps.function import StepFunction
from datenstrecke.engine.transforms.base import BaseLazyTransform
from datenstrecke.engine.transforms.ports import DATA, Signature


class Split(BaseLazyTransform):
    """Divides rows into named parts. Every part is an output port."""

    blamed: ClassVar[str] = "by"

    type: Literal["split"] = "split"
    into: Annotated[dict[Name, float], Field(min_length=2, description="Part, which is an output port, to fraction")]
    by: list[str] = Field(default=[], description="Rows with the same key land in the same part on every build")
    order: str | None = Field(
        default=None, exclude_if=unset, description="A column with the time. The first part gets the oldest rows"
    )
    seed: int = Field(default=0, description="Changes the assignment")

    @override
    def signature(self, functions: Mapping[str, StepFunction]) -> Signature:
        return Signature(self.takes, dict.fromkeys(self.into, "table"))

    @override
    def problems(self) -> list[tuple[str, str]]:
        total = sum(self.into.values())
        found = [] if abs(total - 1) < 1e-9 else [("into", f"The fractions sum to {total:g}, not to 1")]
        both = [("order", "Give one of `by` or `order`")] if self.by and self.order else []
        return [*found, *both]

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frame, keys, place = inputs[DATA], self.by, pl.col("__place")
        if not keys:
            frame, keys = frame.with_row_index("__row"), ["__row"]
        if self.order:
            # Rows of the same moment have the same place, so they stay together.
            placed = frame.with_columns(((pl.col(self.order).rank("min") - 1) / pl.len()).fill_null(0).alias("__place"))
        else:
            # The keys are named here, so that a missing column fails before the hash runs.
            key = pl.struct(pl.col(name).cast(pl.String) for name in keys)
            placed = frame.with_columns(key.map_batches(self.places, return_dtype=pl.Float64).alias("__place"))
        parts, start = {}, 0.0
        for index, (name, fraction) in enumerate(self.into.items()):
            end = 1.0 if index == len(self.into) - 1 else start + fraction
            inside = placed.filter(place >= start, place < end)
            parts[name] = inside.drop("__place", "__row", strict=False)
            start = end
        return parts

    def places(self, keys: pl.Series) -> pl.Series:
        """A number in [0, 1) per row. Polars promises no stable hash between versions, so this one is fixed."""

        def place(row: tuple[str | None, ...]) -> float:
            text = "\x1f".join("\x00" if value is None else value for value in row)
            digest = hashlib.blake2b(f"{self.seed}|{text}".encode(), digest_size=8).digest()
            return int.from_bytes(digest, "big") / 2**64

        return pl.Series([place(row) for row in keys.struct.unnest().iter_rows()], dtype=pl.Float64)
