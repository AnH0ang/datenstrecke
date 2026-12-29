"""What a person asks about a version of a model while they look at it, one question per file.

The answers need the model itself, so they come from the runtime and not from the server.
"""

from datenstrecke.questions.base import BaseQuestion
from datenstrecke.spec import members_load

__all__ = ["BaseQuestion"]

members_load(__name__, __path__)
