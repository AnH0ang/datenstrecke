from typing import Annotated, Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.ops.pick import Chosen


class Treatment(BaseSpec):
    columns: Chosen = Field(description="The columns of numbers to look at")
    method: Literal["iqr", "deviation"] = Field(
        default="iqr", description="How far is too far: from the quartiles, or from the mean in standard deviations"
    )
    factor: Annotated[float, Field(gt=0)] = Field(
        default=1.5, description="How many quartile distances or deviations are allowed. For deviations, 3 is usual"
    )
    action: Literal["mark", "drop", "clip", "null"] = Field(
        default="mark", description="mark adds a column NAME_outlier, clip takes the bound, null clears the value"
    )
    by: list[Column] = Field(default=[], description="Compares each value with its own group only")


class Outliers(BaseBuiltOp):
    outliers: Treatment = Field(description="Finds values far away from the others")

    def build(self, kit: Kit) -> Any:
        spec, column = self.outliers, kit.each(self.outliers.columns)
        if spec.method == "iqr":
            low, high = column.quantile(0.25, "linear"), column.quantile(0.75, "linear")
            width = (high - low) * spec.factor
        else:
            low = high = column.mean()
            width = column.std() * spec.factor
        low, high = ((bound.over(spec.by) if spec.by else bound) for bound in (low - width, high + width))
        inside = column.is_between(low, high)
        match spec.action:
            case "mark":
                return kit.lf.with_columns((~inside).name.suffix("_outlier"))
            case "drop":
                return kit.lf.filter(kit.pl.all_horizontal(inside.fill_null(True)))
            case "clip":
                return kit.lf.with_columns(column.clip(low, high))
            case "null":
                return kit.lf.with_columns(kit.pl.when(inside).then(column))
