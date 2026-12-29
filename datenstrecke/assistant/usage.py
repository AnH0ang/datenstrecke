"""How many tokens an answer took, as the model reported it. Nothing here is estimated."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pydantic_ai.messages import ModelMessage, ModelResponse


@dataclass(frozen=True)
class Usage:
    input: int = 0
    """All that the model read, also what came from its cache."""
    output: int = 0
    cached: int = 0
    unreported: int = 0
    """Steps for which the model said nothing. With some, the numbers above are only a part."""


def usages_read(messages: Sequence["ModelMessage"]) -> Iterator[tuple["ModelResponse", Usage]]:
    """Every response of a conversation, with what its answer took up to there. A new question starts a new answer."""
    from pydantic_ai.messages import ModelRequest, UserPromptPart

    spent = Usage()
    for message in messages:
        if isinstance(message, ModelRequest):
            if any(isinstance(part, UserPromptPart) for part in message.parts):
                spent = Usage()
            continue
        found = message.usage
        # Some servers send zeros in the place of nothing.
        known = found.input_tokens + found.output_tokens > 0
        spent = replace(
            spent,
            input=spent.input + found.input_tokens,
            output=spent.output + found.output_tokens,
            cached=spent.cached + found.cache_read_tokens,
            unreported=spent.unreported + (not known),
        )
        yield message, spent
