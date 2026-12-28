from typing import Any

from pydantic import Field

from datenstrecke.engine.checks.base import BaseCheck, Subject
from datenstrecke.engine.checks.bounds import Verdict
from datenstrecke.engine.expressions import Context


class Approval(BaseCheck):
    approval: str = Field(description="The environment in which a person approves the new snapshot")

    def key(self, context: Context, salt: str = "") -> str:
        # A snapshot that needed no approval on a branch still needs one where it is asked for.
        return super().key(context, salt if context.environment == self.approval else context.environment)

    def asks(self, context: Context) -> bool:
        return context.environment == self.approval

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        if not self.asks(subject.context):
            return Verdict("passed", f"asked only in {self.approval}")
        return Verdict("passed", "approved") if subject.approved else Verdict("waiting", "waits for a person")
