"""The checks of a dataset, one per file. The field that only this check has is its key in YAML."""

from datenstrecke.checks.base import BaseCheck, CheckResult, Subject
from datenstrecke.core.family import members_load

__all__ = ["BaseCheck", "CheckResult", "Subject"]

members_load(__name__, __path__)
