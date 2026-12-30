import json
from typing import Any
from uuid import uuid4

from playwright.sync_api import Page, Route

type Chunk = dict[str, Any]


def says(text: str) -> list[Chunk]:
    return [
        {"type": "text-start", "id": "t"},
        {"type": "text-delta", "id": "t", "delta": text},
        {"type": "text-end", "id": "t"},
    ]


def calls(tool: str, arguments: dict[str, Any]) -> list[Chunk]:
    call = {"toolCallId": f"{tool}-{uuid4()}", "toolName": tool}
    return [{"type": "tool-input-start", **call}, {"type": "tool-input-available", **call, "input": arguments}]


def play_answers(page: Page, *steps: list[Chunk]) -> None:
    """Plays the assistant without a language model: one list of chunks for each step that the Studio asks for."""
    left = list(steps)

    def answer(route: Route) -> None:
        step = left.pop(0) if left else []
        chunks = [{"type": "start"}, {"type": "start-step"}, *step, {"type": "finish-step"}, {"type": "finish"}]
        lines = [f"data: {json.dumps(chunk)}\n\n" for chunk in chunks]
        route.fulfill(
            headers={"Content-Type": "text/event-stream", "x-vercel-ai-ui-message-stream": "v1"},
            body=f"{''.join(lines)}data: [DONE]\n\n",
        )

    page.route("**/conversations/*/answers", answer)
