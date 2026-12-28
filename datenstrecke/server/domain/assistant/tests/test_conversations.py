import uuid

import pytest
from sqlalchemy import func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.assistant.tools import TOOLS
from datenstrecke.server.tests.client import got, posted, problem

ID = str(uuid.uuid4())
QUESTION = {"id": "m1", "role": "user", "parts": [{"type": "text", "text": "Add a filter"}]}
CONVERSATIONS = "/projects/shop/conversations"


def answered(output: object, call: str = "c1") -> dict:
    """The answer of the assistant, after the Studio has run its tool."""
    tool = {"type": "tool-flow_get", "toolCallId": call, "state": "output-available", "input": {}, "output": output}
    return {"id": "m2", "role": "assistant", "parts": [tool]}


async def reader(messages, info):
    """Reads the flow first, and then says what it found."""
    from pydantic_ai.messages import ToolReturnPart
    from pydantic_ai.models.function import DeltaToolCall

    found = [part.content for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
    if found:
        yield f"I see {found[0]}"
    else:
        yield {0: DeltaToolCall(name="flow_get", json_args="{}", tool_call_id="c1")}


def text_of(chunks: list[dict]) -> str:
    return "".join(chunk["delta"] for chunk in chunks if chunk["type"] == "text-delta")


async def test_the_studio_runs_the_tools_of_an_answer(gpt, owner, speaks, ask, client_of):
    speaks(reader)
    first = await ask(owner, ID, QUESTION)
    assert [chunk["toolName"] for chunk in first if chunk["type"] == "tool-input-available"] == ["flow_get"]
    assert text_of(await ask(owner, ID, QUESTION, answered("two nodes"))) == "I see two nodes"

    latest = await got(await client_of(owner), f"{CONVERSATIONS}/latest")
    assert latest["id"] == ID
    assert [message["role"] for message in latest["messages"]] == ["user", "assistant", "assistant"]
    assert latest["messages"][1]["parts"][0]["output"] == "two nodes"
    assert latest["messages"][-1]["parts"][-1]["text"] == "I see two nodes"


async def test_a_conversation_belongs_to_one_person(gpt, shop, owner, speaks, ask, client_of, make, db_session):
    speaks(reader)
    await ask(owner, ID, QUESTION)
    other = await make.member(shop, "analyst")
    client = await client_of(other)
    assert await got(client, f"{CONVERSATIONS}/latest") == {"id": None, "messages": []}
    assert (await client.post(f"{CONVERSATIONS}/{ID}/delete")).status_code == 404
    # Nor can anybody write into it by its ID.
    assert [chunk["type"] for chunk in await ask(other, ID, QUESTION)][-1] in ("error", "finish")
    assert list(await db_session.scalars(select(m.Conversation.user_id))) == [owner.id]

    assert await posted(await client_of(owner), f"{CONVERSATIONS}/{ID}/delete") == {"deleted": True}
    assert await db_session.scalar(select(func.count()).select_from(m.Message)) == 0


@pytest.mark.parametrize(
    ("editing", "sees_rows", "missing"),
    [
        (True, True, set()),
        (True, False, {"preview_create"}),
        (False, True, {"nodes_set", "nodes_delete", "node_rename"}),
    ],
)
async def test_the_tools_depend_on_the_mode_and_on_the_model(
    gpt, owner, speaks, ask, db_session, editing, sees_rows, missing
):
    offered = set()

    async def look(messages, info):
        offered.update(tool.name for tool in info.function_tools)
        yield "Hello"

    speaks(look)
    gpt.sees_rows = sees_rows
    await db_session.commit()
    await ask(owner, ID, QUESTION, editing=editing)
    assert {"schema_get", *(tool.label() for tool in TOOLS)} - offered == missing


async def test_the_server_answers_what_the_schema_says(gpt, owner, speaks, ask):
    from pydantic_ai.messages import ToolReturnPart
    from pydantic_ai.models.function import DeltaToolCall

    async def look(messages, info):
        found = [part.content for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
        if found:
            yield f"{'group_by' in found[0]} {'Grouping' in found[0]}"
        else:
            yield {0: DeltaToolCall(name="schema_get", json_args='{"parts": ["GroupBy"]}', tool_call_id="c1")}

    speaks(look)
    assert text_of(await ask(owner, ID, QUESTION)) == "True True"


async def test_a_new_question_goes_on_where_the_last_one_ended(gpt, owner, speaks, ask):
    async def count(messages, info):
        yield f"{len(messages)} messages"

    speaks(count)
    await ask(owner, ID, QUESTION)
    # The Studio sends only what is new. The rest is on the server.
    assert text_of(await ask(owner, ID, {**QUESTION, "id": "m3"})) == "3 messages"


async def test_a_tool_that_was_stopped_does_not_block_the_next_question(gpt, owner, speaks, ask):
    speaks(reader)
    await ask(owner, ID, QUESTION)
    tool = {"type": "tool-flow_get", "toolCallId": "c1", "state": "output-error", "input": {}, "errorText": "Stopped"}
    stopped = {"id": "m2", "role": "assistant", "parts": [tool]}
    chunks = await ask(owner, ID, stopped, {**QUESTION, "id": "m3"})
    assert "error" not in {chunk["type"] for chunk in chunks}


async def test_an_error_of_the_model_says_what_is_wrong(gpt, owner, speaks, ask):
    async def refuse(messages, info):
        from pydantic_ai.exceptions import ModelHTTPError

        raise ModelHTTPError(401, "gpt", {"error": {"message": "Incorrect key"}})
        yield ""

    speaks(refuse)
    errors = [chunk["errorText"] for chunk in await ask(owner, ID, QUESTION) if chunk["type"] == "error"]
    assert errors == ["The language model answered 401. The key is wrong. Incorrect key"]


async def test_messages_that_make_no_sense_are_refused(gpt, owner, client_of):
    body = {"language_model": "gpt", "editing": True, "messages": [{"id": "m1", "role": "nobody"}]}
    answer = await (await client_of(owner)).post(f"{CONVERSATIONS}/{ID}/answers", json=body)
    assert problem(answer) == (400, "invalid_messages")


async def test_a_viewer_has_no_assistant(shop, client_of, make):
    viewer = await make.member(shop, "viewer")
    assert (await (await client_of(viewer)).get(f"{CONVERSATIONS}/latest")).status_code == 403
