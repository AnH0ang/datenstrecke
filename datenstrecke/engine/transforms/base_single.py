from abc import ABC
from collections.abc import Mapping
from typing import Any, ClassVar, override

from datenstrecke.engine.ops import BaseOp
from datenstrecke.engine.steps.function import StepFunction
from datenstrecke.engine.transforms.base import BaseTransform
from datenstrecke.engine.transforms.base_ops import BaseOpsTransform
from datenstrecke.engine.transforms.ports import DATA, Signature


class BaseSingleTransform(BaseOpsTransform, ABC):
    """An op as a transform of its own.

    It has the name and the settings of the op. Where the op names a port, the transform has the port itself.
    """

    spare: ClassVar[tuple[str, ...]] = ()
    """Outputs for rows that the op leaves out. Naming one in the outputs is what writes them."""

    @override
    def signature(self, functions: Mapping[str, StepFunction]) -> Signature:
        return Signature(self.takes, dict.fromkeys([DATA, *self.wanted()], "table"), self.more, self.spare)

    def wanted(self) -> list[str]:
        return [port for port in self.spare if port in self.outputs]

    def settings(self) -> Any:
        """What stands behind the name of the op."""
        own = {name for name in type(self).model_fields if name not in BaseTransform.model_fields}
        return {**self.model_dump(by_alias=True, include=own), **self.ports()}

    def ports(self) -> dict[str, Any]:
        """The settings of the op that name ports."""
        return {}

    def steps(self) -> dict[str, BaseOp]:
        return {"": BaseOp.parse({self.type: self.settings()})}
